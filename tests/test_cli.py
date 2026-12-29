"""CLI integration tests — Baysöz Labs <baysozlabs@proton.me>."""

from __future__ import annotations

import json
from pathlib import Path

from baysoz_lossledger import ATTRIBUTION, __version__
from baysoz_lossledger.cli import main

from support import expect


def test_version_and_help_attribute_baysöz_labs(capsys: object) -> None:
    try:
        main(["--version"])
    except SystemExit as exc:
        expect(exc.code == 0, "--version exit code")
    out = capsys.readouterr().out
    expect(__version__ in out and ATTRIBUTION in out, "--version attribution")

    try:
        main(["--help"])
    except SystemExit as exc:
        expect(exc.code == 0, "--help exit code")
    out = capsys.readouterr().out
    expect(ATTRIBUTION in out, "--help attribution")


def test_verify_formats_and_gate_exit_codes(tmp_path: Path, capsys: object) -> None:
    clean = tmp_path / "clean.json"
    capsys.readouterr()
    main(["witness", "--name", "clean-pipeline"])
    clean.write_text(capsys.readouterr().out, encoding="utf-8")
    expect(main(["verify", str(clean)]) == 0, "clean verify passes")

    purge = tmp_path / "purge.json"
    capsys.readouterr()
    main(["witness", "--name", "shutdown-batch-purge"])
    purge.write_text(capsys.readouterr().out, encoding="utf-8")
    expect(main(["verify", str(purge)]) == 1, "critical purge fails default gate")
    expect(
        main(["verify", str(purge), "--fail-on", "warning"]) == 1, "warning gate fails on critical"
    )
    expect(main(["verify", str(purge), "--fail-on", "none"]) == 0, "none gate passes")

    capsys.readouterr()
    expect(main(["verify", str(purge), "--format", "json"]) == 1, "json format exit code")
    payload = json.loads(capsys.readouterr().out)
    expect(payload["verdict"] == "CRITICAL_LOSS", "json verdict")
    expect(payload["attribution"] == ATTRIBUTION, "json attribution")

    capsys.readouterr()
    expect(main(["verify", str(purge), "--format", "sarif"]) == 1, "sarif format exit code")
    sarif = json.loads(capsys.readouterr().out)
    expect(sarif["version"] == "2.1.0", "sarif version")
    expect(sarif["runs"][0]["tool"]["driver"]["organization"] == ATTRIBUTION, "sarif attribution")

    output = tmp_path / "report.sarif"
    expect(
        main(["verify", str(purge), "--format", "sarif", "--output", str(output)]) == 1,
        "output exit code",
    )
    expect(
        output.exists() and ATTRIBUTION in output.read_text(encoding="utf-8"),
        "output file attribution",
    )
    expect(capsys.readouterr().out == "", "--output suppresses stdout")


def test_explain_and_witness_subcommands(tmp_path: Path, capsys: object) -> None:
    expect(main(["witness", "--list"]) == 0, "witness list exit")
    listing = capsys.readouterr().out
    expect(ATTRIBUTION in listing and "shutdown-batch-purge" in listing, "witness list attribution")

    expect(main(["witness", "--name", "clean-pipeline"]) == 0, "witness name exit")
    expect(ATTRIBUTION in capsys.readouterr().out, "witness name attribution")

    expect(main(["witness", "--all", "--dir", str(tmp_path)]) == 0, "witness all exit")
    expect(len(list(tmp_path.glob("*.json"))) == 15, "all witnesses written")
    expect(main(["explain", str(tmp_path / "clean-pipeline.json")]) == 0, "explain exit")
    explained = capsys.readouterr().out
    expect(
        "ledger identity" in explained and ATTRIBUTION in explained, "explain content attribution"
    )


def test_invalid_input_returns_exit_code_2(tmp_path: Path, capsys: object) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    expect(main(["verify", str(bad)]) == 2, "malformed JSON exit code")
    expect(ATTRIBUTION in capsys.readouterr().err, "error attribution")
    expect(main(["verify", str(tmp_path / "missing.json")]) == 2, "missing file exit code")
