"""Strict typed snapshot model and validation for the Baysöz Labs loss ledger.

Baysöz Labs <baysozlabs@proton.me>
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from .constants import ATTRIBUTION

VALID_SIGNALS = frozenset({"traces", "metrics", "logs", "profiles"})
VALID_KINDS = frozenset({"receiver", "processor", "exporter"})


class SnapshotError(ValueError):
    """Raised when a ledger snapshot is structurally invalid."""


@dataclass(frozen=True)
class Source:
    emitted: int | None = None
    cursor_delta: int | None = None
    backlog_retained: int = 0
    heartbeat_interval_ms: int | None = None
    heartbeats_expected: int | None = None
    heartbeats_received: int | None = None


@dataclass(frozen=True)
class QueueState:
    capacity: int = 0
    inserted: int = 0
    removed: int = 0
    dropped: int = 0
    backlog_start: int = 0
    backlog_end: int = 0
    persistent: bool = False
    block_on_overflow: bool = False
    internal_batcher: bool = False
    drop_reason: str | None = None


@dataclass(frozen=True)
class ShutdownState:
    signal: str | None = None
    destination_reachable: bool | None = None
    backlog_purged: int = 0
    drain_error: str | None = None


@dataclass(frozen=True)
class PartialSuccess:
    status: int | None = None
    rejected_items: int = 0
    accepted_items: int = 0
    message: str | None = None


@dataclass(frozen=True)
class LastError:
    status: int | str | None = None
    classification: str | None = None
    message: str | None = None


@dataclass(frozen=True)
class Stage:
    id: str
    kind: str
    accepted: int = 0
    sent: int = 0
    send_failed: int = 0
    refused: int = 0
    dropped: int = 0
    sampling_discarded: int = 0
    in_flight_delta: int = 0
    memory_limiter: bool = False
    retry_after_ms: int | None = None
    retry_info: str | None = None
    queue: QueueState | None = None
    shutdown: ShutdownState | None = None
    partial_success: PartialSuccess | None = None
    last_error: LastError | None = None
    sink_delivered: int | None = None


@dataclass(frozen=True)
class Snapshot:
    schema_version: str
    collector_version: str
    signal: str
    pipeline: str
    attribution: str
    window: dict[str, Any] = field(default_factory=dict)
    source: Source = field(default_factory=Source)
    stages: tuple[Stage, ...] = ()
    validation_errors: tuple[str, ...] = ()
    seal: str = ""


def _mapping(value: Any, pointer: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SnapshotError(f"{pointer}: expected object")
    return value


def _text(value: Any, pointer: str, default: str = "") -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        raise SnapshotError(f"{pointer}: expected string")
    return value


def _flag(value: Any, pointer: str, default: bool = False) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise SnapshotError(f"{pointer}: expected boolean")
    return value


def _counter(value: Any, pointer: str, errors: list[str]) -> int:
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        errors.append(f"{pointer}: counter must be a non-negative integer, got {value!r}")
        return 0
    return value


def _opt_counter(value: Any, pointer: str, errors: list[str]) -> int | None:
    if value is None:
        return None
    return _counter(value, pointer, errors)


def _opt_status(value: Any, pointer: str) -> int | str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise SnapshotError(f"{pointer}: status must be an integer or gRPC code string")
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, str) and value.strip():
        return value.strip().upper()
    raise SnapshotError(f"{pointer}: status must be a positive integer or gRPC code string")


def _parse_queue(raw: Any, pointer: str, errors: list[str]) -> QueueState | None:
    if raw is None:
        return None
    obj = _mapping(raw, pointer)
    return QueueState(
        capacity=_counter(obj.get("capacity"), f"{pointer}.capacity", errors),
        inserted=_counter(obj.get("inserted"), f"{pointer}.inserted", errors),
        removed=_counter(obj.get("removed"), f"{pointer}.removed", errors),
        dropped=_counter(obj.get("dropped"), f"{pointer}.dropped", errors),
        backlog_start=_counter(obj.get("backlog_start"), f"{pointer}.backlog_start", errors),
        backlog_end=_counter(obj.get("backlog_end"), f"{pointer}.backlog_end", errors),
        persistent=_flag(obj.get("persistent"), f"{pointer}.persistent"),
        block_on_overflow=_flag(obj.get("block_on_overflow"), f"{pointer}.block_on_overflow"),
        internal_batcher=_flag(obj.get("internal_batcher"), f"{pointer}.internal_batcher"),
        drop_reason=_text(obj.get("drop_reason"), f"{pointer}.drop_reason") or None,
    )


def _parse_shutdown(raw: Any, pointer: str, errors: list[str]) -> ShutdownState | None:
    if raw is None:
        return None
    obj = _mapping(raw, pointer)
    reachable = obj.get("destination_reachable")
    if reachable is not None and not isinstance(reachable, bool):
        raise SnapshotError(f"{pointer}.destination_reachable: expected boolean")
    return ShutdownState(
        signal=_text(obj.get("signal"), f"{pointer}.signal") or None,
        destination_reachable=reachable,
        backlog_purged=_counter(obj.get("backlog_purged"), f"{pointer}.backlog_purged", errors),
        drain_error=_text(obj.get("drain_error"), f"{pointer}.drain_error") or None,
    )


def _parse_partial(raw: Any, pointer: str, errors: list[str]) -> PartialSuccess | None:
    if raw is None:
        return None
    obj = _mapping(raw, pointer)
    status = obj.get("status")
    if status is not None and (isinstance(status, bool) or not isinstance(status, int)):
        raise SnapshotError(f"{pointer}.status: expected HTTP status integer")
    return PartialSuccess(
        status=status,
        rejected_items=_counter(obj.get("rejected_items"), f"{pointer}.rejected_items", errors),
        accepted_items=_counter(obj.get("accepted_items"), f"{pointer}.accepted_items", errors),
        message=_text(obj.get("message"), f"{pointer}.message") or None,
    )


def _parse_last_error(raw: Any, pointer: str) -> LastError | None:
    if raw is None:
        return None
    obj = _mapping(raw, pointer)
    return LastError(
        status=_opt_status(obj.get("status"), f"{pointer}.status"),
        classification=_text(obj.get("classification"), f"{pointer}.classification") or None,
        message=_text(obj.get("message"), f"{pointer}.message") or None,
    )


def _parse_stage(raw: Any, pointer: str, errors: list[str]) -> Stage:
    obj = _mapping(raw, pointer)
    stage_id = _text(obj.get("id"), f"{pointer}.id")
    kind = _text(obj.get("kind"), f"{pointer}.kind")
    if not stage_id:
        raise SnapshotError(f"{pointer}.id: required non-empty string")
    if kind not in VALID_KINDS:
        raise SnapshotError(f"{pointer}.kind: must be one of {sorted(VALID_KINDS)}")
    return Stage(
        id=stage_id,
        kind=kind,
        accepted=_counter(obj.get("accepted"), f"{pointer}.accepted", errors),
        sent=_counter(obj.get("sent"), f"{pointer}.sent", errors),
        send_failed=_counter(obj.get("send_failed"), f"{pointer}.send_failed", errors),
        refused=_counter(obj.get("refused"), f"{pointer}.refused", errors),
        dropped=_counter(obj.get("dropped"), f"{pointer}.dropped", errors),
        sampling_discarded=_counter(
            obj.get("sampling_discarded"), f"{pointer}.sampling_discarded", errors
        ),
        in_flight_delta=_counter(obj.get("in_flight_delta"), f"{pointer}.in_flight_delta", errors),
        memory_limiter=_flag(obj.get("memory_limiter"), f"{pointer}.memory_limiter"),
        retry_after_ms=_opt_counter(obj.get("retry_after_ms"), f"{pointer}.retry_after_ms", errors),
        retry_info=_text(obj.get("retry_info"), f"{pointer}.retry_info") or None,
        queue=_parse_queue(obj.get("queue"), f"{pointer}.queue", errors),
        shutdown=_parse_shutdown(obj.get("shutdown"), f"{pointer}.shutdown", errors),
        partial_success=_parse_partial(
            obj.get("partial_success"), f"{pointer}.partial_success", errors
        ),
        last_error=_parse_last_error(obj.get("last_error"), f"{pointer}.last_error"),
        sink_delivered=_opt_counter(obj.get("sink_delivered"), f"{pointer}.sink_delivered", errors),
    )


def canonical_seal(payload: dict[str, Any]) -> str:
    """Return a deterministic SHA-256 seal over the canonical snapshot document."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def parse_snapshot(payload: Any) -> Snapshot:
    """Parse and validate a ledger snapshot; counter defects become validation_errors."""
    if not isinstance(payload, dict):
        raise SnapshotError("$: expected JSON object")
    errors: list[str] = []
    schema_version = _text(payload.get("schema_version"), "$.schema_version", "1.0")
    if schema_version != "1.0":
        raise SnapshotError("$.schema_version: supported value is '1.0'")
    collector = _mapping(payload.get("collector", {}), "$.collector")
    source_raw = _mapping(payload.get("source", {}), "$.source")
    stages_raw = payload.get("stages")
    if not isinstance(stages_raw, list) or not stages_raw:
        raise SnapshotError("$.stages: required non-empty array")
    signal = _text(collector.get("signal"), "$.collector.signal", "logs")
    if signal not in VALID_SIGNALS:
        raise SnapshotError(f"$.collector.signal: must be one of {sorted(VALID_SIGNALS)}")
    source = Source(
        emitted=_opt_counter(source_raw.get("emitted"), "$.source.emitted", errors),
        cursor_delta=_opt_counter(source_raw.get("cursor_delta"), "$.source.cursor_delta", errors),
        backlog_retained=_counter(
            source_raw.get("backlog_retained"), "$.source.backlog_retained", errors
        ),
        heartbeat_interval_ms=_opt_counter(
            source_raw.get("heartbeat_interval_ms"), "$.source.heartbeat_interval_ms", errors
        ),
        heartbeats_expected=_opt_counter(
            source_raw.get("heartbeats_expected"), "$.source.heartbeats_expected", errors
        ),
        heartbeats_received=_opt_counter(
            source_raw.get("heartbeats_received"), "$.source.heartbeats_received", errors
        ),
    )
    stages = tuple(
        _parse_stage(item, f"$.stages[{idx}]", errors) for idx, item in enumerate(stages_raw)
    )
    window = _mapping(payload.get("window", {}), "$.window")
    attribution = _text(payload.get("attribution"), "$.attribution") or ATTRIBUTION
    if attribution != ATTRIBUTION:
        errors.append(f"$.attribution: expected '{ATTRIBUTION}', got {attribution!r}")
    return Snapshot(
        schema_version=schema_version,
        collector_version=_text(collector.get("version"), "$.collector.version", "unknown"),
        signal=signal,
        pipeline=_text(collector.get("pipeline"), "$.collector.pipeline", "default"),
        attribution=attribution,
        window=dict(window),
        source=source,
        stages=stages,
        validation_errors=tuple(errors),
        seal=canonical_seal(payload),
    )
