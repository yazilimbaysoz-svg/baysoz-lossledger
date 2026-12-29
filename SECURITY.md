# Security Policy — Baysöz Labs <baysozlabs@proton.me>

## Scope

`baysoz-lossledger` processes operational telemetry snapshots offline. It does not open network
sockets, spawn subprocesses, execute templates, load plugins, or evaluate expressions from
input data.

## Threat model

| Surface | Control |
| --- | --- |
| Untrusted snapshot JSON | `json.loads` only; strict structural validation; no `eval`, `exec`, `pickle`, or dynamic imports |
| Counter poisoning | Non-integer, boolean, negative, or missing counters captured as `LL001` and coerced to zero instead of crashing or falsifying conservation |
| Oversized input | No decompression or recursion; bounded by operator file-size limits; pure linear scan |
| Path handling in CLI | `--output` and `--dir` written only to operator-specified paths; no path traversal from snapshot contents |
| Supply chain | Zero third-party runtime dependencies; Python 3.13+ standard library only |
| Secrets in snapshots | Snapshot contents may contain internal hostnames; never log secrets, and treat SARIF artifacts as internal operational data |

## Vulnerability reporting

Report suspected vulnerabilities privately to **Baysöz Labs** <baysozlabs@proton.me>.
Include a minimal adversarial snapshot, the command invoked, and the expected versus observed
verdict. Security advisories are credited to Baysöz Labs <baysozlabs@proton.me>.

## Static and dynamic gates

- `ruff check --select E,F,W,S,B .`
- `semgrep --config p/default --error .`
- `uv run pytest -q` including 15 adversarial witnesses and malformed-input fuzzing.

Attribution: **Baysöz Labs** <baysozlabs@proton.me>.
