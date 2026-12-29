"""Deterministic SARIF 2.1.0 serialization for Baysöz Labs loss-ledger reports.

Baysöz Labs <baysozlabs@proton.me>
"""

from __future__ import annotations

from typing import Any

from .constants import ATTRIBUTION, PROJECT_URL, __version__
from .engine import LedgerReport
from .taxonomy import RULES

SARIF_SCHEMA = "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/sarif-schema-2.1.0.json"


def to_sarif(report: LedgerReport) -> dict[str, Any]:
    """Convert a ledger report into a schema-conformant SARIF 2.1.0 document."""
    rules = []
    for rule in RULES:
        rules.append(
            {
                "id": rule.id,
                "name": rule.id.replace("-", "_"),
                "shortDescription": {"text": rule.title},
                "fullDescription": {"text": f"{rule.rationale} {ATTRIBUTION}"},
                "help": {"text": rule.remediation},
                "defaultConfiguration": {
                    "level": "warning" if rule.level == "warning" else "error"
                },
                "properties": {
                    "severity": rule.level,
                    "reference": rule.reference,
                    "attribution": ATTRIBUTION,
                },
            }
        )

    results = []
    for finding in report.findings:
        results.append(
            {
                "ruleId": finding.rule_id,
                "level": "warning" if finding.level == "warning" else "error",
                "message": {"text": finding.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": report.source_name},
                            "region": {"startLine": 1},
                        },
                        "logicalLocations": [{"name": finding.stage or "ledger"}],
                    }
                ],
                "fingerprints": {"baysozLossLedger/v1": finding.pointer},
                "partialFingerprints": {
                    "baysozLedgerSeal/v1": report.seal,
                    "baysozRuleStage/v1": f"{finding.rule_id}:{finding.stage}",
                },
                "properties": {
                    "severity": finding.level,
                    "pointer": finding.pointer,
                    "evidence": finding.evidence,
                    "attribution": ATTRIBUTION,
                },
            }
        )

    return {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "baysoz-lossledger",
                        "semanticVersion": __version__,
                        "organization": ATTRIBUTION,
                        "informationUri": PROJECT_URL,
                        "rules": rules,
                        "properties": {"attribution": ATTRIBUTION},
                    }
                },
                "invocations": [
                    {
                        "executionSuccessful": True,
                        "exitCode": 0 if report.gate_passed else 1,
                        "exitCodeDescription": report.verdict,
                    }
                ],
                "results": results,
                "properties": {
                    "attribution": ATTRIBUTION,
                    "seal": report.seal,
                    "verdict": report.verdict,
                    "coverage": report.coverage,
                    "unexplained_gap": report.unexplained_gap,
                    "expected_source": report.expected_source,
                    "terminal_delivered": report.terminal_delivered,
                    "explained_losses": report.explained_losses,
                    "retained_backlog": report.retained_backlog,
                },
            }
        ],
    }
