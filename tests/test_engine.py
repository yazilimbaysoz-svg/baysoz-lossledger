"""Conservation engine and taxonomy tests — Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import copy

import pytest
from baysoz_lossledger import (
    ATTRIBUTION,
    SnapshotError,
    get_witness,
    iter_witnesses,
    parse_snapshot,
    reconcile,
)
from baysoz_lossledger.taxonomy import RULE_BY_ID, RULES, classify_status

from support import expect


def test_conservation_identity_holds_for_all_witnesses() -> None:
    for name, witness in iter_witnesses():
        report = reconcile(parse_snapshot(witness["snapshot"]))
        source = report.expected_source
        expect(source is not None, f"{name} must have source ground truth")
        expect(
            source
            == report.terminal_delivered
            + report.explained_losses
            + report.retained_backlog
            + report.unexplained_gap,
            f"{name} global conservation identity",
        )
        expect(report.coverage is not None, f"{name} coverage must be present")


def test_clean_and_observed_quiet_vs_unverified_quiet() -> None:
    clean = reconcile(parse_snapshot(get_witness("clean-pipeline")["snapshot"]))
    expect(clean.verdict == "CLEAN", "clean verdict")
    expect(clean.coverage == "1.000000", "clean coverage")
    expect(clean.gate_passed, "clean gate passes")
    expect(not clean.findings, "clean has no findings")

    quiet = reconcile(parse_snapshot(get_witness("observed-quiet")["snapshot"]))
    expect(quiet.verdict == "OBSERVED_QUIET", "corroborated quiet")
    expect(quiet.gate_passed, "observed quiet gate passes")

    blind = reconcile(parse_snapshot(get_witness("unverified-quiet")["snapshot"]))
    expect(blind.verdict == "UNVERIFIED_QUIET", "unverified quiet")
    expect(not blind.gate_passed, "unverified quiet fails gate")
    expect(blind.findings[0].rule_id == "LL011", "heartbeat finding")


def test_partial_success_desync_and_clean_warning() -> None:
    report = reconcile(parse_snapshot(get_witness("partial-success-desync")["snapshot"]))
    rules = {finding.rule_id for finding in report.findings}
    expect("LL004" in rules, "partial-success desync rule")
    expect(report.explained_losses == 3, "invisible partial loss must be accounted")
    expect(report.unexplained_gap == 0, "partial loss reconciles once evidence is used")

    warn = reconcile(parse_snapshot(get_witness("partial-success-warn-noise")["snapshot"]))
    expect(warn.findings[0].level == "warning", "zero-rejection partial success is warning")
    expect(warn.gate_passed, "warning does not fail default gate")


def test_shutdown_batch_purge_is_critical() -> None:
    report = reconcile(parse_snapshot(get_witness("shutdown-batch-purge")["snapshot"]))
    expect(report.verdict == "CRITICAL_LOSS", "shutdown purge verdict")
    finding = next(item for item in report.findings if item.rule_id == "LL009")
    expect(finding.level == "critical", "shutdown purge severity")
    expect(finding.evidence["backlog_purged"] == 1000, "purged backlog quantity")
    expect(report.terminal_delivered == 0, "zero delivered records")
    expect(report.retained_backlog == 7000, "upstream backpressure retention")


def test_retry_taxonomy_table() -> None:
    expect(classify_status(530) == "retryable", "HTTP 530 retryable")
    expect(classify_status(408) == "retryable", "HTTP 408 retryable")
    expect(classify_status(429) == "retryable", "HTTP 429 retryable")
    expect(classify_status(503) == "retryable", "HTTP 503 retryable")
    expect(classify_status(400) == "permanent", "HTTP 400 permanent")
    expect(classify_status(413) == "permanent", "HTTP 413 permanent")
    expect(classify_status("UNAVAILABLE") == "retryable", "gRPC UNAVAILABLE retryable")
    expect(classify_status("INVALID_ARGUMENT") == "permanent", "gRPC INVALID_ARGUMENT permanent")
    expect(classify_status(200) == "success", "HTTP 200 success")
    expect(classify_status("UNKNOWN_CODE") is None, "unknown status")


def test_counter_poisoning_and_structural_errors() -> None:
    report = reconcile(parse_snapshot(get_witness("counter-poisoning")["snapshot"]))
    expect(any(item.rule_id == "LL001" for item in report.findings), "invalid counter rule")
    expect(report.verdict == "SILENT_GAP", "counter poisoning verdict")

    with pytest.raises(SnapshotError):
        parse_snapshot({"schema_version": "9.9"})
    with pytest.raises(SnapshotError):
        parse_snapshot({"schema_version": "1.0", "stages": []})
    with pytest.raises(SnapshotError):
        parse_snapshot({"schema_version": "1.0", "stages": [{"id": "a", "kind": "invalid"}]})
    with pytest.raises(SnapshotError):
        parse_snapshot([])


def test_rule_catalogue_integrity() -> None:
    from pathlib import Path

    from baysoz_lossledger import taxonomy

    expect(len(RULES) == 14, "14 rules")
    expect(len(RULE_BY_ID) == len(RULES), "unique rule ids")
    expect(
        ATTRIBUTION in Path(taxonomy.__file__).read_text(encoding="utf-8"), "taxonomy attribution"
    )
    for rule in RULES:
        expect(
            bool(rule.rationale and rule.remediation and rule.reference), "complete rule metadata"
        )


def test_source_backpressure_prevents_false_ingress_deficit() -> None:
    snapshot = copy.deepcopy(get_witness("clean-pipeline")["snapshot"])
    snapshot["source"]["emitted"] = 1000
    snapshot["source"]["backlog_retained"] = 500
    for stage in snapshot["stages"]:
        stage["accepted"] = 500
        if "sent" in stage:
            stage["sent"] = 500
            stage["sink_delivered"] = 500
    report = reconcile(parse_snapshot(snapshot))
    expect(report.verdict == "CLEAN", "backpressure retention must not look like loss")
    expect(report.retained_backlog == 500, "retained source backlog")
