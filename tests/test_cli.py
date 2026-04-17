"""Smoke tests for the CLI entry points."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from fints_ledger.cli import build_parser as build_ledger_parser
from fints_ledger.credentials_cli import build_parser as build_creds_parser


def test_ledger_parser_help_contains_main_options(capsys: pytest.CaptureFixture[str]) -> None:
    parser = build_ledger_parser(Path("/tmp"))
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for flag in ("--fetch-data", "--fetch-demo-data", "--analyze", "--drop-data"):
        assert flag in out


def test_credentials_parser_requires_subcommand() -> None:
    parser = build_creds_parser()
    with pytest.raises(SystemExit):
        parser.parse_args([])


@pytest.mark.parametrize("cmd", ["store", "verify"])
def test_credentials_parser_accepts_subcommands(cmd: str) -> None:
    parser = build_creds_parser()
    args = parser.parse_args([cmd])
    assert args.command == cmd


def test_root_script_help_smoke() -> None:
    """``python fints-ledger.py --help`` must exit cleanly from the repo root."""
    repo_root = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [sys.executable, "fints-ledger.py", "--help"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0
    assert "fints-ledger" in result.stdout
