"""Tests deterministas del generador de reportes (sin DB)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from nexus.models.finding import Finding
from nexus.reporting.generator import (
    build_html_report,
    build_markdown_report,
    group_by_owasp,
    read_audit,
    sort_by_severity,
    summarize,
)

TS = datetime(2026, 6, 22, 12, 0, 0, tzinfo=timezone.utc)


def _f(sev="high", owasp=("A03:2021",), title="t", evidence="ev", **kw):
    return Finding(tool="xss_probe", category="web", severity=sev, title=title,
                   description="d", target="http://127.0.0.1:3000", evidence=evidence,
                   owasp_ref=list(owasp), remediation="fix", timestamp=TS, **kw)


def test_group_by_owasp_first_ref_and_otros():
    g = group_by_owasp([_f(owasp=("A01:2021", "A03:2021")), _f(owasp=())])
    assert "A01:2021" in g
    assert "Otros / Sin categoría" in g


def test_sort_by_severity_order():
    out = sort_by_severity([_f(sev="info"), _f(sev="critical"), _f(sev="medium")])
    assert [f.severity for f in out] == ["critical", "medium", "info"]


def test_summarize_counts():
    s = summarize([_f(sev="critical"), _f(sev="high"), _f(sev="high", owasp=())])
    assert s["total"] == 3
    assert s["by_severity"] == {"critical": 1, "high": 2}
    assert s["by_owasp"]["A03:2021"] == 2


def test_markdown_groups_and_summary():
    md = build_markdown_report([_f(sev="critical", title="RCE")], generated_at=TS)
    assert "# Reporte de Pentest" in md
    assert "## Resumen ejecutivo" in md
    assert "## A03:2021" in md
    assert "[CRITICAL] RCE" in md
    assert "proof-of-exploit" in md


def test_markdown_empty():
    md = build_markdown_report([], generated_at=TS)
    assert "Sin findings" in md


def test_html_escapes_injection():
    md_f = _f(evidence="<script>alert(1)</script>", title="<img src=x>")
    htmlout = build_html_report([md_f], generated_at=TS)
    assert "<script>alert(1)</script>" not in htmlout
    assert "&lt;script&gt;" in htmlout
    assert "&lt;img src=x&gt;" in htmlout
    assert "<!DOCTYPE html>" in htmlout


def test_html_severity_class():
    htmlout = build_html_report([_f(sev="critical")], generated_at=TS)
    assert "sev-critical" in htmlout


def test_generated_at_none_is_stable():
    a = build_markdown_report([_f()], generated_at=None)
    b = build_markdown_report([_f()], generated_at=None)
    assert a == b  # determinista, sin datetime.now interno


def test_read_audit_missing_file(tmp_path):
    assert read_audit(tmp_path / "absent.log") == []


def test_read_audit_parses_jsonl(tmp_path):
    p = tmp_path / "audit.log"
    p.write_text(json.dumps({"tool": "x", "decision": "deny"}) + "\n\n{bad\n", encoding="utf-8")
    entries = read_audit(p)
    assert len(entries) == 1
    assert entries[0]["decision"] == "deny"


def test_audit_appendix_in_markdown():
    md = build_markdown_report([_f()], generated_at=TS,
                               audit=[{"timestamp": "t", "tool": "cmdi", "risk": "EXPLOIT",
                                       "decision": "approved", "reason": "ok"}])
    assert "Audit trail" in md
    assert "approved" in md
