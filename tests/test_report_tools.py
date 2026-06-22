"""Tests de las report tools (DB read + file write, sin red, sin guard)."""
from __future__ import annotations

import importlib
import json
from datetime import datetime, timezone

from nexus.models.finding import Finding
from nexus.tools.report import report_html, report_markdown

tool_module = importlib.import_module("nexus.tools.report.tool")

_F = [Finding(tool="xss_probe", category="web", severity="high", title="t",
              description="d", target="http://127.0.0.1:3000", evidence="ev",
              owasp_ref=["A03:2021"], remediation="fix",
              timestamp=datetime(2026, 6, 22, tzinfo=timezone.utc))]


def _patch(monkeypatch, tmp_path, findings):
    monkeypatch.setattr(tool_module, "make_engine", lambda: object())
    monkeypatch.setattr(tool_module, "list_all", lambda engine: findings)
    monkeypatch.setattr(tool_module, "_REPORTS_DIR", tmp_path)


def test_report_markdown_writes_and_returns_json(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, _F)
    out = json.loads(report_markdown.func())
    assert out["count"] == 1
    assert out["by_severity"] == {"high": 1}
    assert out["by_owasp"]["A03:2021"] == 1
    assert out["path"].endswith(".md")
    assert (tmp_path).glob("*.md")


def test_report_html_writes_html(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, _F)
    out = json.loads(report_html.func())
    assert out["path"].endswith(".html")


def test_report_db_error_returns_error_json(monkeypatch, tmp_path):
    def boom():
        raise RuntimeError("no db")
    monkeypatch.setattr(tool_module, "make_engine", boom)
    out = json.loads(report_markdown.func())
    assert out["count"] == 0
    assert "error" in out
