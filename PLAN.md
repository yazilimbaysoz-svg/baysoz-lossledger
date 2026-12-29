# Plan — Baysöz Labs <baysozlabs@proton.me>

## Release 1.0.0 (delivered)

- [x] Live GitHub trend, issue, and portfolio-gap research (`docs/MARKET_RESEARCH.md`).
- [x] Strict schema v1.0 model with frozen dataclasses and SHA-256 canonical seals.
- [x] Exact-integer conservation engine covering receiver, processor, exporter, queue,
      partial-success, shutdown, retry, memory-limiter, sink, and heartbeat evidence.
- [x] 14 deterministic rules (`LL001`–`LL014`) grounded in 2026 OpenTelemetry Collector issues.
- [x] 15 adversarial witnesses with declared expected rule IDs and verdicts.
- [x] Deterministic text, JSON, SARIF 2.1.0, `explain`, and `witness` CLI surfaces.
- [x] Zero-runtime-dependency Python 3.13+ package installed with `uv`.
- [x] Enterprise documentation, CI workflow, MIT license, and quality gates.

## Release 1.1.0 (next)

- [ ] Multi-window ledger diff (`verify --baseline`) to detect conservation drift across
      consecutive collector intervals.
- [ ] Typed HTML/Markdown incident report for post-mortem attachment.
- [ ] Additional witnesses for OTLP profiles signal and Arrow/OTAP transport accounting.

## Release 1.2.0 (horizon 2027)

- [ ] Optional ingestion adapters for Prometheus internal-telemetry scrape text and OTLP/JSON
      exporter diagnostics, still strictly offline.
- [ ] Probabilistic confidence bounds when only sampled internal telemetry is available.

## Quality policy

Every change must pass `uv run pytest -q`, `ruff check --select E,F,W,S,B .`, and
`semgrep --config p/default --error .`, plus a live adversarial witness tribunal with
unanimous PASS before release.

Attribution: **Baysöz Labs** <baysozlabs@proton.me>.
