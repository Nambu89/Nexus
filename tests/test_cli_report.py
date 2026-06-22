"""Test del comando `nexus report`."""
from __future__ import annotations

from datetime import datetime, timezone

from typer.testing import CliRunner

import nexus.__main__ as cli
from nexus.models.finding import Finding

runner = CliRunner()

_F = [Finding(tool="xss_probe", category="web", severity="high", title="t",
              description="d", target="http://127.0.0.1:3000", evidence="ev",
              owasp_ref=["A03:2021"], remediation="fix",
              timestamp=datetime(2026, 6, 22, tzinfo=timezone.utc))]


def test_report_command_writes_md_and_html(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "make_engine", lambda: object())
    monkeypatch.setattr(cli, "list_all", lambda engine: _F)
    result = runner.invoke(cli.app, ["report", "--reports-dir", str(tmp_path)])
    assert result.exit_code == 0
    assert list(tmp_path.glob("*.md"))
    assert list(tmp_path.glob("*.html"))


def test_report_command_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "make_engine", lambda: object())
    monkeypatch.setattr(cli, "list_all", lambda engine: [])
    result = runner.invoke(cli.app, ["report", "--reports-dir", str(tmp_path)])
    assert result.exit_code == 0
