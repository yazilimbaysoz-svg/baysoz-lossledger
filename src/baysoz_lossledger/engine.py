"""Deterministic conservation reconciliation engine for Baysöz Labs loss-ledger snapshots."""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from .model import Snapshot, Stage
from .taxonomy import RULE_BY_ID, classify_status


@dataclass(frozen=True)
class Finding:
    rule_id: str
    level: str
    stage: str
    pointer: str
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "level": self.level,
            "stage": self.stage,
            "pointer": self.pointer,
            "message": self.message,
            "evidence": dict(self.evidence),
        }


@dataclass(frozen=True)
class LedgerReport:
    schema_version: str = "1.0"
    attribution: str = "Baysöz Labs <baysozlabs@proton.me>"
    seal: str = ""
    source_name: str = "snapshot.json"
    signal: str = ""
    pipeline: str = ""
    collector_version: str = ""
    verdict: str = "EVIDENCE_INSUFFICIENT"
    expected_source: int | None = None
    terminal_delivered: int = 0
    explained_losses: int = 0
    retained_backlog: int = 0
    unexplained_gap: int | None = None
    coverage: str | None = None
    findings: tuple[Finding, ...] = ()
    equations: tuple[str, ...] = ()

    @property
    def gate_passed(self) -> bool:
        return not any(item.level in {"critical", "error"} for item in self.findings)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "attribution": self.attribution,
            "seal": self.seal,
            "source_name": self.source_name,
            "collector": {
                "version": self.collector_version,
                "signal": self.signal,
                "pipeline": self.pipeline,
            },
            "verdict": self.verdict,
            "accounting": {
                "expected_source": self.expected_source,
                "terminal_delivered": self.terminal_delivered,
                "explained_losses": self.explained_losses,
                "retained_backlog": self.retained_backlog,
                "unexplained_gap": self.unexplained_gap,
                "coverage": self.coverage,
            },
            "equations": list(self.equations),
            "findings": [item.as_dict() for item in self.findings],
            "gate": {
                "passed": not any(item.level in {"critical", "error"} for item in self.findings),
                "critical": sum(1 for item in self.findings if item.level == "critical"),
                "error": sum(1 for item in self.findings if item.level == "error"),
                "warning": sum(1 for item in self.findings if item.level == "warning"),
            },
        }


def _finding(rule_id: str, stage: str, pointer: str, message: str, **evidence: Any) -> Finding:
    rule = RULE_BY_ID[rule_id]
    return Finding(
        rule_id=rule_id,
        level=rule.level,
        stage=stage,
        pointer=pointer,
        message=message,
        evidence=evidence,
    )


def _ingress_accounted(stage: Stage) -> int:
    return stage.accepted + stage.refused + stage.dropped


def _outflow(stage: Stage) -> int:
    return stage.accepted - stage.sampling_discarded - stage.in_flight_delta


def _partial_extra(stage: Stage) -> int:
    if stage.partial_success is None:
        return 0
    return max(0, stage.partial_success.rejected_items - stage.send_failed)


def _stage_losses(stage: Stage) -> int:
    total = stage.refused + stage.dropped + stage.sampling_discarded + stage.send_failed
    total += _partial_extra(stage)
    if stage.queue is not None:
        total += stage.queue.dropped
    if stage.shutdown is not None:
        total += stage.shutdown.backlog_purged
    return total


def _retained(stage: Stage) -> int:
    total = stage.in_flight_delta
    if stage.queue is not None:
        total += stage.queue.backlog_end
    return total


def _exporter_disposition(stage: Stage) -> int:
    return stage.sent + _stage_losses(stage) + _retained(stage)


def reconcile(snapshot: Snapshot, source_name: str = "snapshot.json") -> LedgerReport:
    """Reconcile a parsed snapshot into a deterministic ledger report."""
    findings: list[Finding] = []
    equations: list[str] = []

    for error in snapshot.validation_errors:
        findings.append(_finding("LL001", "snapshot", error.split(":", 1)[0], error))

    expected_source = snapshot.source.emitted
    if expected_source is None:
        expected_source = snapshot.source.cursor_delta
    expected_ingress: int | None = None
    if expected_source is not None:
        expected_ingress = expected_source - snapshot.source.backlog_retained

    for index, stage in enumerate(snapshot.stages):
        ptr = f"$.stages[{index}]"
        ingress = _ingress_accounted(stage)
        if expected_ingress is not None:
            delta = expected_ingress - ingress
            if delta != 0:
                if index == 0:
                    findings.append(
                        _finding(
                            "LL002",
                            stage.id,
                            f"{ptr}.accepted",
                            f"receiver ingress deficit of {delta} items against source ground truth",
                            expected=expected_ingress,
                            accounted=ingress,
                            delta=delta,
                        )
                    )
                else:
                    findings.append(
                        _finding(
                            "LL003",
                            stage.id,
                            f"{ptr}.accepted",
                            f"stage conservation violation of {delta} items from upstream outflow",
                            expected=expected_ingress,
                            accounted=ingress,
                            delta=delta,
                            upstream=snapshot.stages[index - 1].id,
                        )
                    )

        equations.append(
            f"{stage.id} [{stage.kind}]: ingress {ingress} = accepted {stage.accepted} "
            f"+ refused {stage.refused} + dropped {stage.dropped}; "
            f"outflow {_outflow(stage)}"
        )

        if stage.sampling_discarded > stage.accepted:
            findings.append(
                _finding(
                    "LL014",
                    stage.id,
                    f"{ptr}.sampling_discarded",
                    f"sampling discards {stage.sampling_discarded} items from accepted {stage.accepted}",
                    accepted=stage.accepted,
                    sampling_discarded=stage.sampling_discarded,
                )
            )

        if (
            stage.memory_limiter
            and stage.refused > 0
            and stage.retry_after_ms is None
            and stage.retry_info is None
        ):
            findings.append(
                _finding(
                    "LL010",
                    stage.id,
                    f"{ptr}.refused",
                    f"memory_limiter refused {stage.refused} items without RetryInfo or Retry-After",
                    refused=stage.refused,
                )
            )

        if stage.last_error is not None:
            derived = classify_status(stage.last_error.status)
            declared = stage.last_error.classification
            if derived in {"retryable", "permanent"} and declared in {"retryable", "permanent"}:
                if declared != derived:
                    findings.append(
                        _finding(
                            "LL006",
                            stage.id,
                            f"{ptr}.last_error.classification",
                            f"status {stage.last_error.status} is {derived} but classified as {declared}",
                            status=str(stage.last_error.status),
                            expected_classification=derived,
                            declared_classification=declared,
                        )
                    )

        if stage.kind == "exporter":
            disposition = _exporter_disposition(stage)
            delta = stage.accepted - disposition
            equations.append(
                f"{stage.id} [exporter ledger]: accepted {stage.accepted} = sent {stage.sent} "
                f"+ losses {_stage_losses(stage)} + retained {_retained(stage)}"
                + (f" + residue {delta}" if delta != 0 else "")
            )
            if delta != 0:
                findings.append(
                    _finding(
                        "LL003",
                        stage.id,
                        f"{ptr}.sent",
                        f"exporter disposition residue of {delta} items",
                        accepted=stage.accepted,
                        disposition=disposition,
                        delta=delta,
                    )
                )

            partial = stage.partial_success
            if partial is not None:
                if partial.rejected_items > stage.send_failed:
                    findings.append(
                        _finding(
                            "LL004",
                            stage.id,
                            f"{ptr}.partial_success.rejected_items",
                            f"partial-success rejected {partial.rejected_items} items while "
                            f"send_failed is {stage.send_failed}",
                            rejected_items=partial.rejected_items,
                            send_failed=stage.send_failed,
                            invisible_loss=_partial_extra(stage),
                        )
                    )
                if (
                    partial.status is not None
                    and 200 <= partial.status <= 299
                    and partial.rejected_items == 0
                ):
                    findings.append(
                        _finding(
                            "LL005",
                            stage.id,
                            f"{ptr}.partial_success.status",
                            "partial-success response with zero rejected items emits warning noise",
                            status=partial.status,
                            rejected_items=partial.rejected_items,
                        )
                    )

            queue = stage.queue
            if queue is not None:
                lhs = queue.backlog_start + queue.inserted
                rhs = queue.removed + queue.dropped + queue.backlog_end
                purged = stage.shutdown.backlog_purged if stage.shutdown is not None else 0
                rhs += purged
                equations.append(
                    f"{stage.id} [queue]: start {queue.backlog_start} + inserted {queue.inserted} "
                    f"= removed {queue.removed} + dropped {queue.dropped} + purged {purged} "
                    f"+ end {queue.backlog_end}"
                )
                if lhs != rhs:
                    findings.append(
                        _finding(
                            "LL007",
                            stage.id,
                            f"{ptr}.queue.backlog_end",
                            f"queue backlog conservation violation of {lhs - rhs} items",
                            expected=lhs,
                            accounted=rhs,
                            delta=lhs - rhs,
                        )
                    )
                if queue.dropped > 0 and (
                    queue.drop_reason is None
                    or (queue.block_on_overflow and "shutdown" not in queue.drop_reason.lower())
                ):
                    findings.append(
                        _finding(
                            "LL008",
                            stage.id,
                            f"{ptr}.queue.dropped",
                            f"queue dropped {queue.dropped} items without a consistent drop reason",
                            dropped=queue.dropped,
                            block_on_overflow=queue.block_on_overflow,
                            drop_reason=queue.drop_reason,
                        )
                    )

            shutdown = stage.shutdown
            if (
                shutdown is not None
                and shutdown.backlog_purged > 0
                and queue is not None
                and queue.persistent
                and queue.internal_batcher
                and (shutdown.signal or "").upper() == "SIGTERM"
                and shutdown.destination_reachable is False
            ):
                findings.append(
                    _finding(
                        "LL009",
                        stage.id,
                        f"{ptr}.shutdown.backlog_purged",
                        f"SIGTERM drain purged {shutdown.backlog_purged} committed persistent-queue items",
                        backlog_purged=shutdown.backlog_purged,
                        drain_error=shutdown.drain_error,
                    )
                )

            if stage.sink_delivered is not None and stage.sent != stage.sink_delivered:
                findings.append(
                    _finding(
                        "LL012",
                        stage.id,
                        f"{ptr}.sink_delivered",
                        f"exporter sent {stage.sent} items but sink observed {stage.sink_delivered}",
                        sent=stage.sent,
                        sink_delivered=stage.sink_delivered,
                        delta=stage.sent - stage.sink_delivered,
                    )
                )

        expected_ingress = _outflow(stage)

    last_exporter = next(
        (stage for stage in reversed(snapshot.stages) if stage.kind == "exporter"), None
    )
    sink_delivered = 0
    if last_exporter is not None:
        sink_delivered = (
            last_exporter.sink_delivered
            if last_exporter.sink_delivered is not None
            else last_exporter.sent
        )
    explained_losses = sum(_stage_losses(stage) for stage in snapshot.stages)
    retained_backlog = sum(_retained(stage) for stage in snapshot.stages)
    source_retained = snapshot.source.backlog_retained
    total_retained = retained_backlog + source_retained

    unexplained_gap: int | None = None
    coverage: str | None = None
    if expected_source is not None:
        unexplained_gap = expected_source - (sink_delivered + explained_losses + total_retained)
        equations.append(
            f"ledger identity: source {expected_source} = delivered {sink_delivered} "
            f"+ explained_losses {explained_losses} + retained {total_retained} "
            f"(source {source_retained}) + unexplained_gap {unexplained_gap}"
        )
        if unexplained_gap != 0:
            findings.append(
                _finding(
                    "LL013",
                    "ledger",
                    "$.source.emitted",
                    f"unexplained conservation residue of {unexplained_gap} items",
                    expected_source=expected_source,
                    delivered=sink_delivered,
                    explained_losses=explained_losses,
                    retained=total_retained,
                    unexplained_gap=unexplained_gap,
                )
            )
        if expected_source > 0:
            ratio = Fraction(expected_source - abs(unexplained_gap), expected_source)
            ratio = max(Fraction(0), min(Fraction(1), ratio))
            coverage = f"{float(ratio):.6f}"
        else:
            coverage = "1.000000" if unexplained_gap == 0 else "0.000000"

    source = snapshot.source
    heartbeats_complete = (
        source.heartbeats_expected is not None
        and source.heartbeats_received is not None
        and source.heartbeats_received >= source.heartbeats_expected
    )
    heartbeat_window_known = (
        source.heartbeats_expected is not None and source.heartbeats_received is not None
    )
    if heartbeat_window_known and not heartbeats_complete:
        findings.append(
            _finding(
                "LL011",
                "collector",
                "$.source.heartbeats_received",
                f"received {source.heartbeats_received} of {source.heartbeats_expected} heartbeats",
                expected=source.heartbeats_expected,
                received=source.heartbeats_received,
            )
        )
    if expected_source == 0 and not heartbeats_complete:
        findings.append(
            _finding(
                "LL011",
                "collector",
                "$.source.heartbeats_expected",
                "zero source emissions without complete collector liveness heartbeats",
                expected=source.heartbeats_expected,
                received=source.heartbeats_received,
            )
        )

    findings.sort(key=lambda item: (item.rule_id, item.stage, item.pointer))

    levels = {item.level for item in findings}
    if "critical" in levels:
        verdict = "CRITICAL_LOSS"
    elif "error" in levels:
        if expected_source == 0 and not heartbeats_complete:
            verdict = "UNVERIFIED_QUIET"
        elif expected_source is not None and unexplained_gap != 0:
            verdict = "SILENT_GAP"
        elif explained_losses > 0:
            verdict = "EXPLAINED_LOSS"
        else:
            verdict = "CONTROL_DEFECT"
    elif expected_source == 0 and heartbeats_complete and sink_delivered == 0:
        verdict = "OBSERVED_QUIET"
    elif expected_source is None or not heartbeat_window_known:
        verdict = "EVIDENCE_INSUFFICIENT"
    else:
        verdict = "CLEAN"

    return LedgerReport(
        seal=snapshot.seal,
        source_name=source_name,
        signal=snapshot.signal,
        pipeline=snapshot.pipeline,
        collector_version=snapshot.collector_version,
        verdict=verdict,
        expected_source=expected_source,
        terminal_delivered=sink_delivered,
        explained_losses=explained_losses,
        retained_backlog=total_retained,
        unexplained_gap=unexplained_gap,
        coverage=coverage,
        findings=tuple(findings),
        equations=tuple(equations),
    )
