"""Rule catalogue and exporter error-retry taxonomy for the Baysöz Labs loss ledger.

Baysöz Labs <baysozlabs@proton.me>
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    level: str
    rationale: str
    remediation: str
    reference: str


RULES: tuple[Rule, ...] = (
    Rule(
        id="LL001",
        title="Non-integer or negative counter",
        level="error",
        rationale="Internal telemetry counters are monotonic non-negative integers; invalid values corrupt conservation.",
        remediation="Fix the exporter of the snapshot or the collector internal-telemetry scrape pipeline.",
        reference="Baysöz Labs ledger schema v1.0",
    ),
    Rule(
        id="LL002",
        title="Receiver ingress deficit",
        level="error",
        rationale="Receiver accepted plus refused plus dropped does not reconcile with source emissions.",
        remediation="Compare receiver cursor/ack evidence with source emissions before declaring traffic absence.",
        reference="open-telemetry/opentelemetry-collector#5056",
    ),
    Rule(
        id="LL003",
        title="Stage conservation violation",
        level="error",
        rationale="Upstream outflow does not equal downstream ingress minus explicit drops, refusals, and sampling.",
        remediation="Instrument the missing drop/refusal counter or fix the pipeline wiring between stages.",
        reference="open-telemetry/opentelemetry-collector#5056",
    ),
    Rule(
        id="LL004",
        title="Partial-success desync with internal telemetry",
        level="error",
        rationale="OTLP partial-success rejected items exceed exporter send_failed; losses are invisible to alerts.",
        remediation="Record partial-success rejected items in exporter_send_failed_* internal telemetry.",
        reference="open-telemetry/opentelemetry-collector#16213",
    ),
    Rule(
        id="LL005",
        title="Warning-level clean partial success",
        level="warning",
        rationale="A 2xx OTLP partial-success response with zero rejected items emits spurious warnings.",
        remediation="Suppress partial-success warning logs when rejected_items is zero.",
        reference="open-telemetry/opentelemetry-collector#13476",
    ),
    Rule(
        id="LL006",
        title="Retryable error misclassified as permanent",
        level="error",
        rationale="Transient HTTP/gRPC failures classified as permanent drop telemetry instead of requeuing it.",
        remediation="Align retry_on_failure classification with RFC 9110 status semantics and gRPC codes.",
        reference="open-telemetry/opentelemetry-collector#15382, #16256, opentelemetry-collector-contrib#49208",
    ),
    Rule(
        id="LL007",
        title="Sending-queue backlog conservation violation",
        level="error",
        rationale="backlog_start + inserted != removed + dropped + purged + backlog_end.",
        remediation="Reconcile persistent-queue storage state with queue_sender counters.",
        reference="open-telemetry/opentelemetry-collector#10367",
    ),
    Rule(
        id="LL008",
        title="Inconsistent queue overflow accounting",
        level="error",
        rationale="Queue drops lack a reason or contradict block_on_overflow configuration.",
        remediation="Report explicit queue drop reason and align block_on_overflow with queue capacity policy.",
        reference="open-telemetry/opentelemetry-collector#15747",
    ),
    Rule(
        id="LL009",
        title="Graceful shutdown purges persistent queue backlog",
        level="critical",
        rationale="SIGTERM drain with internal batcher and unreachable destination deletes committed records.",
        remediation="Mark drain-time failures as shutdown errors so unacked items remain on disk for restart.",
        reference="open-telemetry/opentelemetry-collector#16705",
    ),
    Rule(
        id="LL010",
        title="Memory-limiter refusal without backpressure signal",
        level="error",
        rationale="memory_limiter refused items without RetryInfo/Retry-After cause silent upstream loss.",
        remediation="Expose configurable RetryInfo/Retry-After on memory-limiter refusals.",
        reference="open-telemetry/opentelemetry-collector#16628",
    ),
    Rule(
        id="LL011",
        title="Heartbeat contradiction or unverified quiet window",
        level="error",
        rationale="Collector heartbeats are missing while source traffic is zero, so quiet cannot be distinguished from blindness.",
        remediation="Restore collector internal-telemetry heartbeats before asserting an absence of traffic.",
        reference="Baysöz Labs quiet-vs-blind-spot invariant",
    ),
    Rule(
        id="LL012",
        title="Sink delivery disagreement",
        level="error",
        rationale="Exporter sent counter disagrees with observed sink delivery, hiding post-exporter loss.",
        remediation="Reconcile sink ground truth with exporter telemetry and check for in-flight batches.",
        reference="open-telemetry/opentelemetry-collector#16389",
    ),
    Rule(
        id="LL013",
        title="Unexplained conservation residue",
        level="error",
        rationale="Source emissions minus terminal disposition, explained losses, and retained backlog is non-zero.",
        remediation="Locate the unaccounted stage and add explicit drop/refusal accounting or repair delivery.",
        reference="Baysöz Labs conservation identity",
    ),
    Rule(
        id="LL014",
        title="Sampling discard exceeds stage inflow",
        level="error",
        rationale="Declared sampling discards more items than the stage could have received.",
        remediation="Correct sampling_discarded counters or the stage ordering in the snapshot.",
        reference="Baysöz Labs sampling-exclusion invariant",
    ),
)

RULE_BY_ID: dict[str, Rule] = {rule.id: rule for rule in RULES}

RETRYABLE_HTTP = frozenset({408, 429, 500, 502, 503, 504, 530})
PERMANENT_HTTP = frozenset({400, 401, 403, 404, 405, 410, 413, 415, 422})
RETRYABLE_GRPC = frozenset(
    {"UNAVAILABLE", "DEADLINE_EXCEEDED", "RESOURCE_EXHAUSTED", "ABORTED", "INTERNAL", "UNKNOWN"}
)
PERMANENT_GRPC = frozenset(
    {
        "INVALID_ARGUMENT",
        "PERMISSION_DENIED",
        "UNAUTHENTICATED",
        "NOT_FOUND",
        "ALREADY_EXISTS",
        "FAILED_PRECONDITION",
        "UNIMPLEMENTED",
        "OUT_OF_RANGE",
        "DATA_LOSS",
    }
)


def classify_status(status: int | str | None) -> str | None:
    """Classify an HTTP status or gRPC code as retryable, permanent, or unknown."""
    if isinstance(status, int):
        if status in RETRYABLE_HTTP or 500 <= status <= 599:
            return "retryable"
        if status in PERMANENT_HTTP or 400 <= status <= 499:
            return "permanent"
        if 200 <= status <= 399:
            return "success"
        return "unknown"
    if isinstance(status, str):
        code = status.strip().upper()
        if code in RETRYABLE_GRPC:
            return "retryable"
        if code in PERMANENT_GRPC:
            return "permanent"
    return None
