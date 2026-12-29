"""SARIF 2.1.0 contract tests — Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import json

from baysoz_lossledger import (
    ATTRIBUTION,
    PROJECT_URL,
    __version__,
    get_witness,
    parse_snapshot,
    reconcile,
    to_sarif,
)
from baysoz_lossledger.sarif import SARIF_SCHEMA
from baysoz_lossledger.taxonomy import RULES

from support import expect


def test_sarif_schema_and_attribution() -> None:
    report = reconcile(
        parse_snapshot(get_witness("shutdown-batch-purge")["snapshot"]), "purge.json"
    )
    doc = to_sarif(report)
    expect(doc["version"] == "2.1.0", "SARIF version")
    expect(doc["$schema"] == SARIF_SCHEMA, "SARIF schema URI")
    run = doc["runs"][0]
    driver = run["tool"]["driver"]
    expect(driver["organization"] == ATTRIBUTION, "driver organization attribution")
    expect(driver["semanticVersion"] == __version__, "driver semantic version")
    expect(driver["informationUri"] == PROJECT_URL, "driver information URI")
    expect(len(driver["rules"]) == len(RULES), "all rules declared")
    expect(run["properties"]["attribution"] == ATTRIBUTION, "run property attribution")
    expect(run["invocations"][0]["exitCode"] == 1, "invocation exit code reflects gate")
    expect(run["results"][0]["ruleId"] == "LL009", "critical finding present")


def test_sarif_fingerprints_and_determinism() -> None:
    payload = get_witness("partial-success-desync")["snapshot"]
    first = to_sarif(reconcile(parse_snapshot(payload), "ledger.json"))
    second = to_sarif(reconcile(parse_snapshot(payload), "ledger.json"))
    expect(
        json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True),
        "deterministic SARIF",
    )
    result = first["runs"][0]["results"][0]
    expect("baysozLossLedger/v1" in result["fingerprints"], "stable fingerprint")
    expect(result["partialFingerprints"]["baysozLedgerSeal/v1"], "ledger seal fingerprint")
    expect(result["properties"]["attribution"] == ATTRIBUTION, "result attribution")
