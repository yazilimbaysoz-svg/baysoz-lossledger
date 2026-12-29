"""Deterministic adversarial witness fixtures for the Baysöz Labs loss ledger."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from typing import Any

ATTRIBUTION = "Baysöz Labs <baysozlabs@proton.me>"


def _clean(emitted: int = 1000, heartbeats_expected: int = 10) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "attribution": ATTRIBUTION,
        "collector": {"version": "0.167.0", "signal": "logs", "pipeline": "logs/prod"},
        "window": {"seconds": 10},
        "source": {
            "emitted": emitted,
            "heartbeats_expected": heartbeats_expected,
            "heartbeats_received": heartbeats_expected,
        },
        "stages": [
            {"id": "journald", "kind": "receiver", "accepted": emitted},
            {
                "id": "memory_limiter",
                "kind": "processor",
                "accepted": emitted,
                "memory_limiter": True,
            },
            {
                "id": "otlp",
                "kind": "exporter",
                "accepted": emitted,
                "sent": emitted,
                "sink_delivered": emitted,
            },
        ],
    }


def _witness(
    name: str,
    description: str,
    expected_rules: tuple[str, ...],
    expected_verdict: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "expected_rules": list(expected_rules),
        "expected_verdict": expected_verdict,
        "attribution": ATTRIBUTION,
        "snapshot": payload,
    }


def _build_witnesses() -> dict[str, dict[str, Any]]:
    catalogue: dict[str, dict[str, Any]] = {}

    def add(
        name: str,
        description: str,
        expected_rules: tuple[str, ...],
        expected_verdict: str,
        mutate: Any,
    ) -> None:
        payload = _clean()
        mutate(payload)
        catalogue[name] = _witness(name, description, expected_rules, expected_verdict, payload)

    add(
        "clean-pipeline",
        "Balanced 1000-item logs pipeline with complete heartbeats.",
        (),
        "CLEAN",
        lambda _: None,
    )

    def quiet(payload: dict[str, Any]) -> None:
        payload["source"]["emitted"] = 0
        for stage in payload["stages"]:
            stage["accepted"] = 0
            if "sent" in stage:
                stage["sent"] = 0
                stage["sink_delivered"] = 0

    add(
        "observed-quiet",
        "Zero source traffic corroborated by complete collector heartbeats.",
        (),
        "OBSERVED_QUIET",
        quiet,
    )

    def unverified_quiet(payload: dict[str, Any]) -> None:
        quiet(payload)
        payload["source"]["heartbeats_received"] = 0

    add(
        "unverified-quiet",
        "Zero source traffic with missing liveness heartbeats (blind window).",
        ("LL011",),
        "UNVERIFIED_QUIET",
        unverified_quiet,
    )

    def partial_desync(payload: dict[str, Any]) -> None:
        exporter = payload["stages"][2]
        exporter["sent"] = 997
        exporter["sink_delivered"] = 997
        exporter["send_failed"] = 0
        exporter["partial_success"] = {
            "status": 200,
            "accepted_items": 997,
            "rejected_items": 3,
            "message": "Duplicate TimeSeries encountered",
        }

    add(
        "partial-success-desync",
        "OTLP partial success drops 3 points with zero send_failed increment (OTel #16213).",
        ("LL004",),
        "EXPLAINED_LOSS",
        partial_desync,
    )

    def partial_warn(payload: dict[str, Any]) -> None:
        exporter = payload["stages"][2]
        exporter["partial_success"] = {"status": 200, "accepted_items": 1000, "rejected_items": 0}

    add(
        "partial-success-warn-noise",
        "2xx partial success with zero rejected items produces warning noise (OTel #13476).",
        ("LL005",),
        "CLEAN",
        partial_warn,
    )

    def misclass_530(payload: dict[str, Any]) -> None:
        exporter = payload["stages"][2]
        exporter["sent"] = 0
        exporter["sink_delivered"] = 0
        exporter["send_failed"] = 1000
        exporter["last_error"] = {"status": 530, "classification": "permanent"}

    add(
        "retry-misclass-530",
        "Cloudflare HTTP 530 incorrectly classified permanent (OTel #15382).",
        ("LL006",),
        "EXPLAINED_LOSS",
        misclass_530,
    )

    def misclass_408(payload: dict[str, Any]) -> None:
        exporter = payload["stages"][2]
        exporter["sent"] = 0
        exporter["sink_delivered"] = 0
        exporter["send_failed"] = 1000
        exporter["last_error"] = {"status": 408, "classification": "permanent"}

    add(
        "retry-misclass-408",
        "HTTP 408 Request Timeout incorrectly classified permanent (OTel #16256).",
        ("LL006",),
        "EXPLAINED_LOSS",
        misclass_408,
    )

    def queue_drift(payload: dict[str, Any]) -> None:
        exporter = payload["stages"][2]
        exporter["sent"] = 700
        exporter["sink_delivered"] = 700
        exporter["queue"] = {
            "capacity": 1000,
            "inserted": 1000,
            "removed": 700,
            "dropped": 0,
            "backlog_start": 0,
            "backlog_end": 400,
            "persistent": True,
        }

    add(
        "queue-backlog-drift",
        "Queue backlog end exceeds start + inserted - removed (phantom records).",
        ("LL003", "LL007", "LL013"),
        "SILENT_GAP",
        queue_drift,
    )

    def queue_overflow(payload: dict[str, Any]) -> None:
        exporter = payload["stages"][2]
        exporter["sent"] = 900
        exporter["sink_delivered"] = 900
        exporter["queue"] = {
            "capacity": 1000,
            "inserted": 1000,
            "removed": 900,
            "dropped": 100,
            "backlog_start": 0,
            "backlog_end": 0,
            "block_on_overflow": True,
        }

    add(
        "queue-overflow-silent",
        "Queue drops 100 items with no drop reason despite block_on_overflow.",
        ("LL008",),
        "EXPLAINED_LOSS",
        queue_overflow,
    )

    def shutdown_purge(payload: dict[str, Any]) -> None:
        payload["source"]["emitted"] = 8000
        payload["source"]["backlog_retained"] = 7000
        payload["stages"] = [
            {"id": "journald", "kind": "receiver", "accepted": 1000},
            {
                "id": "otlp",
                "kind": "exporter",
                "accepted": 1000,
                "sent": 0,
                "sink_delivered": 0,
                "queue": {
                    "capacity": 1000,
                    "inserted": 1000,
                    "removed": 0,
                    "dropped": 0,
                    "backlog_start": 0,
                    "backlog_end": 0,
                    "persistent": True,
                    "block_on_overflow": True,
                    "internal_batcher": True,
                },
                "shutdown": {
                    "signal": "SIGTERM",
                    "destination_reachable": False,
                    "backlog_purged": 1000,
                    "drain_error": "interrupted due to shutdown: connection refused",
                },
                "last_error": {"status": "UNAVAILABLE", "classification": "retryable"},
            },
        ]

    add(
        "shutdown-batch-purge",
        "SIGTERM with internal batcher deletes 1000 committed queue items (OTel #16705).",
        ("LL009",),
        "CRITICAL_LOSS",
        shutdown_purge,
    )

    def memory_refusal(payload: dict[str, Any]) -> None:
        payload["stages"][1] = {
            "id": "memory_limiter",
            "kind": "processor",
            "accepted": 900,
            "refused": 100,
            "memory_limiter": True,
        }
        payload["stages"][2]["accepted"] = 900
        payload["stages"][2]["sent"] = 900
        payload["stages"][2]["sink_delivered"] = 900

    add(
        "memory-limiter-refusal",
        "memory_limiter refuses 100 items without Retry-After/RetryInfo (OTel #16628).",
        ("LL010",),
        "EXPLAINED_LOSS",
        memory_refusal,
    )

    def counter_poison(payload: dict[str, Any]) -> None:
        payload["stages"][0]["accepted"] = -100
        payload["stages"][1]["refused"] = 1.5
        payload["stages"][2]["sent"] = True
        payload["stages"][2]["sink_delivered"] = 0

    add(
        "counter-poisoning",
        "Negative, float, and boolean internal-telemetry counters.",
        ("LL001", "LL002", "LL003", "LL013"),
        "SILENT_GAP",
        counter_poison,
    )

    def sink_disagreement(payload: dict[str, Any]) -> None:
        payload["stages"][2]["sink_delivered"] = 995

    add(
        "sink-disagreement",
        "Exporter reports 1000 sent while sink observed 995 (OTel #16389).",
        ("LL012", "LL013"),
        "SILENT_GAP",
        sink_disagreement,
    )

    def sampling_overdiscard(payload: dict[str, Any]) -> None:
        payload["stages"][1]["sampling_discarded"] = 2000

    add(
        "sampling-overdiscard",
        "Tail sampler declares more discarded items than accepted.",
        ("LL003", "LL013", "LL014"),
        "SILENT_GAP",
        sampling_overdiscard,
    )

    def heartbeat_loss(payload: dict[str, Any]) -> None:
        payload["source"]["heartbeats_received"] = 4

    add(
        "heartbeat-loss",
        "Collector emits only 4 of 10 heartbeats during active traffic.",
        ("LL011",),
        "CONTROL_DEFECT",
        heartbeat_loss,
    )

    return catalogue


WITNESSES: dict[str, dict[str, Any]] = _build_witnesses()
WITNESS_IDS: tuple[str, ...] = tuple(WITNESSES)


def get_witness(name: str) -> dict[str, Any]:
    """Return a deep copy of a named adversarial witness."""
    if name not in WITNESSES:
        raise KeyError(f"unknown witness {name!r}; choose from {', '.join(WITNESS_IDS)}")
    return copy.deepcopy(WITNESSES[name])


def iter_witnesses() -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield all witness pairs in deterministic catalogue order."""
    for name in WITNESS_IDS:
        yield name, get_witness(name)
