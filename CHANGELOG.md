# Changelog — Baysöz Labs <baysozlabs@proton.me>

All notable changes to `baysoz-lossledger` are documented here.

## [1.0.0] - 2026-12-29

### Added

- Offline OpenTelemetry Collector internal-telemetry conservation engine with exact integer
  and rational coverage arithmetic (`LL001`–`LL014`).
- Partial-success reconciliation targeting OTel Collector #16213 and #13476.
- Persistent-queue shutdown purge detection targeting OTel Collector #16705.
- HTTP/gRPC retry taxonomy targeting OTel Collector #15382, #16256 and contrib #49208.
- Memory-limiter backpressure, queue overflow, sink delivery, heartbeat corroboration, and
  quiet-vs-blind-spot verdicts.
- Deterministic text, JSON, SARIF 2.1.0, `explain`, and `witness` CLI surfaces.
- 15 adversarial witness fixtures and comprehensive pytest suite.
- CI workflow, documentation, and MIT license attributed to Baysöz Labs.

Attribution: **Baysöz Labs** <baysozlabs@proton.me>.
