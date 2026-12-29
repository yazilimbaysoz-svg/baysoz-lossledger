"""Test support helpers — Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(f"{message} — Baysöz Labs <baysozlabs@proton.me>")
