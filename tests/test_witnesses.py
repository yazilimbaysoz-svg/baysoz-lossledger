"""Adversarial witness regression suite — Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import json

from baysoz_lossledger import (
    ATTRIBUTION,
    WITNESS_IDS,
    get_witness,
    iter_witnesses,
    parse_snapshot,
    reconcile,
)

from support import expect


def test_witness_catalogue_completeness() -> None:
    expect(len(WITNESS_IDS) == 15, "expected 15 adversarial witnesses")
    expect(len(set(WITNESS_IDS)) == len(WITNESS_IDS), "witness names must be unique")
    for name, witness in iter_witnesses():
        expect(witness["attribution"] == ATTRIBUTION, f"{name} attribution")
        expect(witness["name"] == name, f"{name} name field")
        expect(witness["snapshot"]["attribution"] == ATTRIBUTION, f"{name} snapshot attribution")


def test_every_witness_matches_declared_rules_and_verdict() -> None:
    for name, witness in iter_witnesses():
        report = reconcile(parse_snapshot(witness["snapshot"]), source_name=f"{name}.json")
        observed = {finding.rule_id for finding in report.findings}
        missing = set(witness["expected_rules"]) - observed
        expect(not missing, f"{name} missing rules {sorted(missing)}")
        expect(report.verdict == witness["expected_verdict"], f"{name} verdict {report.verdict}")
        expect(report.attribution == ATTRIBUTION, f"{name} report attribution")


def test_witness_isolation_and_determinism() -> None:
    first = get_witness("shutdown-batch-purge")
    first["snapshot"]["source"]["emitted"] = 1
    second = get_witness("shutdown-batch-purge")
    expect(second["snapshot"]["source"]["emitted"] == 8000, "witness must be deep-copied")
    report_a = reconcile(parse_snapshot(second["snapshot"]))
    report_b = reconcile(parse_snapshot(json.loads(json.dumps(second["snapshot"]))))
    expect(report_a.seal == report_b.seal, "canonical seal must be deterministic")
    expect(report_a.as_dict() == report_b.as_dict(), "reports must be deterministic")
