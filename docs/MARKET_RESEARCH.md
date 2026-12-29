# Market Research & Ecosystem Justification

**Baysöz Labs** <baysozlabs@proton.me> · systems-observability division · 2026-12-29

## 1. Research methodology

Live GitHub mining performed on 2026-12-29 using `gh search repos` and `gh search issues`,
cross-checked against the 100-repository Baysöz Labs catalogue in
`/home/runner/work/_temp/existing-repos.json`:

- `gh search repos "observability" --sort stars --limit 10`
- `gh search repos "otel arrow" --sort stars --limit 10`
- `gh search repos "ebpf observability" --sort stars --limit 12`
- `gh search issues "opentelemetry collector" "config validation is:open"`
- `gh search issues "repo:open-telemetry/opentelemetry-collector" "data loss"`
- `gh search issues "repo:open-telemetry/opentelemetry-collector" "partial success"`
- `gh search issues "repo:open-telemetry/opentelemetry-collector-contrib" "profiles" "is:open"`
- `gh search issues "prometheus" "cardinality"`
- `gh issue view` on #16213 and #16705 for primary-source failure mechanics.

## 2. High-star ecosystem signal

| Ecosystem repository | Stars (observed) | Language | Relevance |
| --- | ---: | --- | --- |
| `netdata/netdata` | 82,078 | Go | Full-stack observability, collects OTLP + NetFlow + IPMI |
| `grafana/grafana` | 78,635 | Go | De-facto visualization and alerting layer |
| `cilium/cilium` | 26,082 | Go | eBPF networking/security/observability substrate |
| `deepflowio/deepflow` | 4,346 | Go | eBPF distributed tracing and profiling |
| `open-telemetry/otel-arrow` | 485 | Rust | Next-generation OTAP columnar transport |

The center of gravity for production telemetry ingestion is unambiguously the OpenTelemetry
ecosystem: collectors, backends, and eBPF agents now converge on OTLP. What is missing is not
another exporter, dashboard, or schema linter — it is **an independent conservation proof that
the data a source emitted actually reached a sink, or an exact account of where it died**.

## 3. Primary-source pain points (2026 open issues)

Mined directly from `open-telemetry/opentelemetry-collector` and contrib:

1. **#16213** (opened 2026-10-21, OPEN): *"Record dropped data points from 'partial success
   response' as errors in internal telemetry metrics."* An `otlphttp` exporter to Google Cloud
   Monitoring returned `dropped_data_points: 3` with `INVALID_ARGUMENT / Duplicate TimeSeries`,
   yet `otelcol_exporter_send_failed_metric_points` did not increment. **Alerting is blind to
   partial-success data loss.** Our witness `partial-success-desync` reproduces this exact shape
   and rule `LL004` detects the invisibility gap.
2. **#16705** (opened 2026-12-16, OPEN): *"[exporterhelper/queuebatch] Graceful shutdown while
   destination is unreachable deletes the entire persistent-queue backlog."* With persistent
   queue + `sending_queue.batch` + `SIGTERM` + unreachable sink, 0/8000 records were delivered on
   five independent runs; `SIGKILL` was safe (200/200, 400/400). `dropped_items` logs in both
   losing and non-losing runs (#10367). Our witness `shutdown-batch-purge` models the exact
   8000 emitted / 1000 queue capacity / 7000 source-retained / 1000 purged geometry, and rule
   `LL009` emits a **CRITICAL** finding.
3. **#16628** (2026-12-10, OPEN): *"[extension/memorylimiter] return a configurable
   `RetryInfo`/`Retry-After` on refused requests."* Refused telemetry has no backpressure
   contract → `LL010`.
4. **#16256** (2026-10-28, OPEN): *"otlphttp exporter: treat HTTP 408 Request Timeout as
   retryable"*; **#15382** (2026-10-15, OPEN): *"Cloudflare HTTP 530 response treated as
   permanent error"*; contrib **#49208**: *"transient errors incorrectly classified as
   Permanent in log and trace bulk indexers"* → `LL006` with an explicit HTTP/gRPC retry taxonomy.
5. **#5056** (OPEN): *"`obsreport`'s TracesDropped/MetricsDropped/LogsDropped are not actually
   used"*; **#15747** (2026-12-10, OPEN): *"Unbounded memory growth in queuebatch split path"*;
   **#16389**: *"Data accepted by the server (2xx) is reported as dropped when the response body
   cannot be read"* → `LL002`, `LL003`, `LL007`, `LL008`, `LL012`.
6. **#13476** (OPEN): *"[OTLP Clients] A Partial Success with 0 rejected records should not be a
   warning"* → `LL005`.
7. **#52155** (2026-10-19, OPEN) and the `[pkg/ottl] Add support for profiles sub-types` cluster
   (#40157–#40165) confirm that profiles are the emerging fourth signal, while the same
   accounting blind spots apply to all four signals. `baysoz-lossledger` is signal-parametric
   (`traces`, `metrics`, `logs`, `profiles`).

## 4. The unsolved operator question: quiet vs. lost vs. blind

When a dashboard goes flat, three hypotheses are observationally equivalent under naive
alerting: (a) no traffic occurred, (b) traffic occurred and was explicitly dropped/refused,
(c) the collector itself stopped observing and the absence is a blind spot. Existing tooling
answers neither (b) nor (c) because counters are siloed per component and partial-success
payloads are not reconciled with internal telemetry or sink ground truth.

`baysoz-lossledger` introduces an **exact integer conservation identity**:

```
source.emitted = terminal_delivered
               + sum(refused + dropped + sampling_discarded + send_failed
                     + partial_success_invisible + queue.dropped + shutdown.backlog_purged)
               + retained_backlog (stage in-flight + queue backlog + source backpressure)
               + unexplained_gap
```

Combined with collector heartbeat corroboration (`LL011`), this identity yields seven
auditable verdicts: `CLEAN`, `OBSERVED_QUIET`, `UNVERIFIED_QUIET`, `EXPLAINED_LOSS`,
`CONTROL_DEFECT`, `SILENT_GAP`, `CRITICAL_LOSS`, plus `EVIDENCE_INSUFFICIENT` when ground
truth is absent. Coverage is computed exactly via `fractions.Fraction` — zero floating-point
drift in accounting.

## 5. Non-redundancy within the Baysöz Labs 2026-2027 portfolio

The existing 100 repositories are overwhelmingly **static conformance / adversarial-witness
oracles** over configuration or wire formats. Adjacent projects and the exact boundary:

| Adjacent existing repo | Scope | Why `baysoz-lossledger` is distinct |
| --- | --- | --- |
| `baysoz-queueproof` | Exporter-helper queue/batching/backpressure *simulation* from config | We reconcile *observed* runtime counter snapshots and partial-success responses into a conservation proof, including sink ground truth and shutdown purge |
| `baysoz-collectorcfg` | Collector pipeline-graph config security/reliability lint | We never parse collector YAML; we audit runtime telemetry evidence |
| `baysoz-samplegate`, `baysoz-samplerproof` | Tail-sampling policy footguns and consistent-probability `tracestate` | We treat sampling as an explicit exclusion term in the conservation identity (`LL014`), not a sampling-policy oracle |
| `baysoz-tracebond`, `baysoz-exemplarproof`, `baysoz-otlpmetricgate` | OTLP payload structural integrity and link/exemplar correlation | We operate on aggregate internal-telemetry accounting across all four signals |
| `baysoz-cardguard`, `baysoz-metricpact` | Prometheus cardinality and exposition contract | Different data source and different invariant |
| `baysoz-profcanon` | pprof canonicalization | Different invariant |

Zero entries in `existing-repos.json` mention `loss`, `ledger`, `conservation`, `internal
telemetry`, `partial success`, `freshness`, `staleness`, `gap`, `blind`, `heartbeat`, or
`representative`. `baysoz-lossledger` occupies a genuinely uncovered, high-value niche.

## 6. Why Python 3.13 + `uv`, zero services

- **Deterministic, offline, hermetic**: pure standard library (`argparse`, `dataclasses`,
  `fractions`, `hashlib`, `json`, `pathlib`); no network I/O, no broker, no database, no local
  LLM. Safe to run inside air-gapped CI and incident-response sandboxes.
- **Exact arithmetic**: `int` and `Fraction` avoid float drift in multi-million-item counters.
- **Composable CI gate**: deterministic text, JSON, and SARIF 2.1.0 output with stable SHA-256
  ledger seals and rule fingerprints; `--fail-on critical|error|warning|none` for progressive
  adoption.
- **Python 3.13+ typing**: `from __future__ import annotations`, frozen dataclasses, strict
  runtime validation — production-grade library ergonomics with zero heavy runtime deps.
- **Alignment with 2026-2027 direction**: as OpenTelemetry Collector migrates to `queuebatch`
  and stabilizes internal telemetry metrics + partial-success reporting, independent
  conservation arbitration becomes a prerequisite for trustworthy SLOs, not a nice-to-have.

## 7. Attribution

All research, design, and implementation by **Baysöz Labs** <baysozlabs@proton.me>.
