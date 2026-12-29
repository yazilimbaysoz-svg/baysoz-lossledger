# Baysöz Labs <baysozlabs@proton.me> — baysoz-lossledger

[![CI](https://github.com/yazilimbaysoz-svg/baysoz-lossledger/actions/workflows/ci.yml/badge.svg)](https://github.com/yazilimbaysoz-svg/baysoz-lossledger/actions/workflows/ci.yml)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![SARIF 2.1.0](https://img.shields.io/badge/output-SARIF%202.1.0-purple.svg)](docs/ARCHITECTURE.md)
[![Baysöz Labs](https://img.shields.io/badge/engineered%20by-Bays%C3%B6z%20Labs-black.svg)](mailto:baysozlabs@proton.me)

Offline OpenTelemetry Collector internal-telemetry conservation and partial-success loss-ledger
oracle with deterministic adversarial witnesses and SARIF 2.1.0 CI gates.
Engineered by **Baysöz Labs** (`baysozlabs@proton.me`).

## Why this exists

Production telemetry pipelines silently lose data while dashboards stay green. In 2026 the
OpenTelemetry Collector's own issue tracker documents the exact blind spots:
partial-success rejections are invisible to `exporter_send_failed_*` (#16213),
graceful `SIGTERM` drains with the internal batcher delete the entire persistent-queue
backlog (#16705), transient HTTP 408/530 responses are treated as permanent (#16256, #15382),
and `obsreport` drop counters are not consistently wired (#5056).
`baysoz-lossledger` turns a declarative snapshot of source ground truth, internal counters,
queue state, partial-success responses, sink delivery, and collector heartbeats into an exact
integer conservation proof that separates **observed quiet** from **silent loss**.

## Install

```bash
uv venv
uv pip install -e .
uv pip install pytest
uv run pytest -q
```

Python 3.13+ standard library only; no services, daemons, network calls, or local LLMs.

## Architecture

```
source ground truth + heartbeats
        │
        ▼
  strict snapshot model ──► stage conservation solver ──► 14 deterministic rules (LL001–LL014)
        │                          │                                │
        │                          ▼                                ▼
        └──────────────► exact integer ledger identity ──► text / JSON / SARIF 2.1.0 CI gate
                                   ▲
                   15 adversarial witnesses (witness subcommand)
```

Full design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
market justification: [docs/MARKET_RESEARCH.md](docs/MARKET_RESEARCH.md) ·
roadmap: [PLAN.md](PLAN.md) · security: [SECURITY.md](SECURITY.md).

## CLI

```bash
baysoz-lossledger --version
baysoz-lossledger --help
baysoz-lossledger witness --list
baysoz-lossledger witness --name shutdown-batch-purge > ledger.json
baysoz-lossledger verify ledger.json --format sarif --fail-on critical --output results.sarif
baysoz-lossledger explain ledger.json
```

Exit codes: `0` gate passed, `1` gate failed, `2` invalid input.

## Real CLI output

```text
$ baysoz-lossledger --version
baysoz-lossledger 1.0.0 — Baysöz Labs <baysozlabs@proton.me>

$ baysoz-lossledger witness --name shutdown-batch-purge > ledger.json
$ baysoz-lossledger verify ledger.json
baysoz-lossledger 1.0.0 | Baysöz Labs <baysozlabs@proton.me>
verdict: CRITICAL_LOSS | gate: FAIL | seal: dbedbf7613d23e35
signal: logs | pipeline: logs/prod | collector: 0.167.0
source: 8000 | delivered: 0 | explained_losses: 1000 | retained: 7000 | unexplained_gap: 0 | coverage: 1.000000
findings: 1
  [CRITICAL] LL009 otlp $.stages[1].shutdown.backlog_purged :: SIGTERM drain purged 1000 committed persistent-queue items
equations:
  journald [receiver]: ingress 1000 = accepted 1000 + refused 0 + dropped 0; outflow 1000
  otlp [exporter]: ingress 1000 = accepted 1000 + refused 0 + dropped 0; outflow 1000
  otlp [exporter ledger]: accepted 1000 = sent 0 + losses 1000 + retained 0
  otlp [queue]: start 0 + inserted 1000 = removed 0 + dropped 0 + purged 1000 + end 0
  ledger identity: source 8000 = delivered 0 + explained_losses 1000 + retained 7000 (source 7000) + unexplained_gap 0
```

```text
$ baysoz-lossledger witness --name partial-success-desync > ledger.json
$ baysoz-lossledger verify ledger.json --format json
{
  "verdict": "EXPLAINED_LOSS",
  "accounting": {
    "expected_source": 1000,
    "terminal_delivered": 997,
    "explained_losses": 3,
    "retained_backlog": 0,
    "unexplained_gap": 0,
    "coverage": "1.000000"
  },
  "findings": [
    {
      "rule_id": "LL004",
      "level": "error",
      "message": "partial-success rejected 3 items while send_failed is 0"
    }
  ]
}
```

## Library usage

```python
from baysoz_lossledger import parse_snapshot, reconcile, to_sarif

report = reconcile(parse_snapshot(snapshot_dict), source_name="collector-snapshot.json")
sarif = to_sarif(report)
assert report.verdict == "CLEAN"
```

## Quality gates

```bash
uv run pytest -q
ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

## License & attribution

MIT — Copyright (c) 2026 **Baysöz Labs** <baysozlabs@proton.me>.
