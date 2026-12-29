# Architecture

**Baysöz Labs** <baysozlabs@proton.me> · `baysoz-lossledger` 1.0.0

## 1. System boundary

`baysoz-lossledger` is an offline, deterministic library and CLI. It performs **no network
calls, no file watches, no subprocesses, and no telemetry collection**. It consumes a signed-off
JSON ledger snapshot assembled from already-available operational evidence (source cursors,
collector internal telemetry, OTLP partial-success responses, queue/persistent-storage state,
sink ground truth, and collector heartbeats) and returns a conservation verdict plus SARIF
2.1.0 CI artifacts.

```
  ┌──────────────────────────────────────────────────────────────────────────┐
  │ Ledger snapshot (JSON, schema_version 1.0)                              │
  │  source.emitted / backlog_retained / heartbeats                         │
  │  stages[]: receiver → processor* → exporter                             │
  │    accepted, sent, send_failed, refused, dropped, sampling_discarded,    │
  │    in_flight_delta, queue, shutdown, partial_success, last_error,        │
  │    sink_delivered, memory_limiter, retry_after_ms, retry_info            │
  └───────────────────────────────┬──────────────────────────────────────────┘
                                  ▼
  ┌──────────────────────────────────────────────────────────────────────────┐
  │ model.parse_snapshot  →  frozen dataclass graph + SHA-256 canonical seal │
  │  strict types; invalid counters captured as LL001 rather than crashing   │
  └───────────────────────────────┬──────────────────────────────────────────┘
                                  ▼
  ┌──────────────────────────────────────────────────────────────────────────┐
  │ engine.reconcile                                                        │
  │  1. per-stage ingress/outflow conservation (LL002, LL003, LL014)         │
  │  2. exporter disposition & partial-success reconciliation (LL004, LL005) │
  │  3. queue backlog & overflow invariants (LL007, LL008)                   │
  │  4. shutdown / retry / memory-limiter taxonomy (LL006, LL009, LL010)      │
  │  5. sink delivery & global ledger identity (LL012, LL013)                │
  │  6. heartbeat corroboration & quiet vs blind-spot verdict (LL011)        │
  └───────────────────────────────┬──────────────────────────────────────────┘
                                  ▼
  ┌──────────────────────────────────────────────────────────────────────────┐
  │ LedgerReport ⇒ text | JSON | SARIF 2.1.0 | explain | --fail-on gate      │
  └──────────────────────────────────────────────────────────────────────────┘
```

## 2. Module layout

| Module | Responsibility |
| --- | --- |
| `src/baysoz_lossledger/model.py` | Frozen immutable snapshot model, strict structural validation, canonical SHA-256 seal |
| `src/baysoz_lossledger/taxonomy.py` | 14-rule catalogue (severity, rationale, remediation, upstream issue refs) and HTTP/gRPC retry classification |
| `src/baysoz_lossledger/engine.py` | Deterministic conservation solver, verdict derivation, exact rational coverage |
| `src/baysoz_lossledger/sarif.py` | SARIF 2.1.0 emission with stable fingerprints and tool organization attribution |
| `src/baysoz_lossledger/witnesses.py` | 15 adversarial witness fixtures with declared expected rules and verdicts |
| `src/baysoz_lossledger/cli.py` | `verify`, `explain`, `witness` subcommands and CI exit-code gate |
| `src/baysoz_lossledger/__init__.py` | Public API surface, version, attribution |

## 3. Conservation algebra

For stage `i`:

```
ingress_accounted(i) = accepted(i) + refused(i) + dropped(i)
outflow(i)           = accepted(i) - sampling_discarded(i) - in_flight_delta(i)
expected_ingress(0)  = source.emitted - source.backlog_retained
expected_ingress(i)  = outflow(i - 1)
```

For exporter stage `e`:

```
partial_invisible(e) = max(0, partial_success.rejected_items - send_failed)
losses(e) = refused + dropped + sampling_discarded + send_failed
          + partial_invisible + queue.dropped + shutdown.backlog_purged
retained(e) = in_flight_delta + queue.backlog_end
disposition(e) = sent + losses(e) + retained(e)
```

Queue identity:

```
queue.backlog_start + queue.inserted
  = queue.removed + queue.dropped + shutdown.backlog_purged + queue.backlog_end
```

Global ledger identity (exact integers):

```
source.emitted = terminal_delivered + sum(losses) + sum(retained) + source.backlog_retained
               + unexplained_gap
```

`terminal_delivered` uses `sink_delivered` ground truth when provided, otherwise exporter
`sent`. `coverage = clamp((source.emitted - |unexplained_gap|) / source.emitted, 0, 1)` is
computed with `fractions.Fraction` and rendered to six decimals.

## 4. Determinism & integrity guarantees

- Findings sorted by `(rule_id, stage, pointer)`; rule catalogue is an immutable tuple.
- `canonical_seal` is a SHA-256 over compact, key-sorted, UTF-8 JSON of the input snapshot;
  identical semantics always yield identical seals.
- SARIF `partialFingerprints` bind each finding to both the ledger seal and `rule:stage`,
  enabling stable CI diffing and deduplication.
- Exit codes: `0` gate pass, `1` gate fail, `2` malformed input/usage.

## 5. Verdict state machine

```
critical finding                       → CRITICAL_LOSS
error + zero emissions + weak heartbeat → UNVERIFIED_QUIET
error + non-zero unexplained_gap        → SILENT_GAP
error + explained losses                → EXPLAINED_LOSS
error + otherwise                       → CONTROL_DEFECT
zero emissions + complete heartbeats    → OBSERVED_QUIET
missing ground truth or heartbeats      → EVIDENCE_INSUFFICIENT
otherwise                               → CLEAN
```

Warnings (e.g. `LL005`) do not fail the default `--fail-on error` gate.

## 6. Attribution

Architecture designed and authored by **Baysöz Labs** <baysozlabs@proton.me>.
