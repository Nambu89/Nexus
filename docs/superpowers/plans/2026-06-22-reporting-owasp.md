# Reporting (OWASP + proof-of-exploit) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A deterministic (non-LLM) report generator that reads findings from the DB and emits an OWASP-grouped report in markdown + HTML with per-finding proof-of-exploit evidence; exposed as `@tool`s (report_markdown/report_html) for the ReportAgent and a `nexus report` CLI command.

**Architecture:** Pure `reporting/generator.py` (`build_markdown_report`/`build_html_report`, group by OWASP, sort by severity, executive summary, html.escape all finding-derived strings) + `read_audit` helper. `writer.py` extended for `.html`. Two unguarded `@tool`s load findings + render + write. ReportAgent wired; CLI `nexus report --audit`.

**Tech Stack:** Python 3.12 stdlib (`html`, `json`, `datetime`, `pathlib`), httpx not used here, agent_framework `@tool`, Typer CLI, `nexus.models.Finding`, `nexus.storage.{list_all, make_engine}`, `nexus.reporting.writer`. pytest/ruff/mypy.

## Global Constraints

- **Design doc:** `docs/design/2026-06-22-reporting-owasp.md` (D-001..D-008). Honor it.
- **`generator.py` is PURE:** no imports of `nexus.storage`, `httpx`, `agent_framework`. Takes `list[Finding]`, returns `str`. Deterministic given input — NEVER call `datetime.now` inside; `generated_at=None` → stable render ("—").
- **html.escape EVERY finding-derived string** in HTML (title, description, evidence, remediation, target, owasp refs, raw_output-serialized, group name, audit values). Findings carry attacker-controlled payloads → anti-XSS.
- **Report tools have NO `@guard`** (DB read + local file write, not a network action against a target). `@tool(approval_mode="never_require")`. Mirror `tools/meta/findings_query.py` (try/except → JSON with `error`, never raise to LLM).
- **Do NOT** change the gateway, the Finding schema, the repo API, or `write_report`'s existing signature/`.md` default (extension is additive).
- **No new dependencies.** HTML = string template + inline CSS.
- **Grouping:** by `owasp_ref[0]`; empty → `"Otros / Sin categoría"` (always last). Groups ordered lexicographically; within a group, severity rank critical>high>medium>low>info, tie-break `timestamp` asc.
- **Verify:** `pytest -q && ruff check . && mypy src/nexus/reporting src/nexus/tools/report` (<60s). `mypy src` has 4 PRE-EXISTING errors (nmap/sqli core) — not this slice.
- **Commits via PowerShell** (bash_gate). End commit messages with a blank line then `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

### Canonical interfaces
- `generator.build_markdown_report(findings, *, target=None, generated_at=None, audit=None) -> str`
- `generator.build_html_report(findings, *, target=None, generated_at=None, audit=None) -> str`
- `generator.read_audit(path: Path) -> list[dict]`
- `generator.{group_by_owasp, sort_by_severity, summarize, severity_class}` (pure helpers)
- `writer.build_report_filename(target, *, now=None, ext="md") -> str`; `writer.write_report_html(html, *, target, reports_dir=Path("./reports"), now=None) -> Path`
- `tools/report/report_markdown() -> str`, `report_html() -> str` (`@tool`, no guard)
- CLI: `nexus report [--audit] [--reports-dir PATH]`

---

## Task 1: `reporting/generator.py` (pure) + read_audit

**Files:**
- Create: `src/nexus/reporting/generator.py`
- Test: `tests/test_report_generator.py`

**Interfaces:**
- Produces: the generator functions + helpers + `read_audit` (signatures above).

- [ ] **Step 1: Write `tests/test_report_generator.py` (failing)**

```python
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
```

- [ ] **Step 2: Run → FAIL**

Run: `pytest tests/test_report_generator.py -q`
Expected: FAIL (ModuleNotFoundError nexus.reporting.generator).

- [ ] **Step 3: Implement `src/nexus/reporting/generator.py`**

```python
"""Generador determinista de reportes de pentest. Puro: sin DB/red/LLM.

build_markdown_report / build_html_report agrupan findings por OWASP (primer
ref; vacío -> "Otros"), ordenan por severidad, y renderizan un paquete de
evidencia proof-of-exploit por finding. HTML escapa todo string derivado de
finding (anti-inyección).
"""
from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path

from nexus.models.finding import Finding

SEVERITY_ORDER = ("critical", "high", "medium", "low", "info")
OTROS = "Otros / Sin categoría"
_SEV_COLOR = {"critical": "#b00020", "high": "#d35400", "medium": "#c79100",
              "low": "#2e7d32", "info": "#607d8b"}


def _owasp_key(f: Finding) -> str:
    return f.owasp_ref[0] if f.owasp_ref else OTROS


def group_by_owasp(findings: list[Finding]) -> dict[str, list[Finding]]:
    groups: dict[str, list[Finding]] = {}
    for f in findings:
        groups.setdefault(_owasp_key(f), []).append(f)
    return groups


def _sev_rank(sev: str) -> int:
    return SEVERITY_ORDER.index(sev) if sev in SEVERITY_ORDER else len(SEVERITY_ORDER)


def sort_by_severity(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: (_sev_rank(f.severity), f.timestamp))


def summarize(findings: list[Finding]) -> dict:
    by_sev: dict[str, int] = {}
    by_owasp: dict[str, int] = {}
    for f in findings:
        by_sev[f.severity] = by_sev.get(f.severity, 0) + 1
        key = _owasp_key(f)
        by_owasp[key] = by_owasp.get(key, 0) + 1
    return {"total": len(findings), "by_severity": by_sev, "by_owasp": by_owasp}


def severity_class(sev: str) -> str:
    return f"sev-{sev}"


def _ordered_groups(groups: dict[str, list[Finding]]) -> list[str]:
    keys = sorted(k for k in groups if k != OTROS)
    if OTROS in groups:
        keys.append(OTROS)
    return keys


def _ts(dt: datetime | None) -> str:
    return dt.isoformat() if dt is not None else "—"


def read_audit(path: Path) -> list[dict]:
    """Lee el audit JSONL best-effort. Fichero ausente -> []. Nunca lanza."""
    try:
        raw = path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError):
        return []
    out: list[dict] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except (json.JSONDecodeError, ValueError):
            continue
    return out


# --------------------------------------------------------------------------- md
def build_markdown_report(findings: list[Finding], *, target: str | None = None,
                          generated_at: datetime | None = None,
                          audit: list[dict] | None = None) -> str:
    s = summarize(findings)
    lines = [
        "# Reporte de Pentest — Nexus",
        f"Generado: {_ts(generated_at)}  ·  Target: {target or 'varios'}",
        "",
        "## Resumen ejecutivo",
        f"- Total de findings: {s['total']}",
        "- Por severidad: " + " · ".join(
            f"{sev} {s['by_severity'].get(sev, 0)}" for sev in SEVERITY_ORDER),
        "- Por OWASP: " + (" · ".join(f"{g} {n}" for g, n in s["by_owasp"].items()) or "—"),
        "",
    ]
    groups = group_by_owasp(findings)
    for g in _ordered_groups(groups):
        gf = sort_by_severity(groups[g])
        lines.append(f"## {g} — {len(gf)} findings")
        for f in gf:
            lines.extend(_md_finding(f))
        lines.append("")
    if not findings:
        lines.append("_Sin findings._")
    if audit is not None:
        lines.extend(_md_audit(audit))
    return "\n".join(lines) + "\n"


def _md_finding(f: Finding) -> list[str]:
    out = [
        f"### [{f.severity.upper()}] {f.title}",
        f"- Target: {f.target}  ·  Timestamp: {f.timestamp.isoformat()}  ·  "
        f"OWASP: {', '.join(f.owasp_ref) or '—'}",
        f"- Descripción: {f.description}",
        "- Evidencia (proof-of-exploit):",
        "```",
        f.evidence or "(sin evidencia)",
        "```",
        f"- Remediación: {f.remediation or '—'}",
    ]
    if f.raw_output:
        out += ["- raw_output:", "```", json.dumps(f.raw_output, ensure_ascii=False), "```"]
    return out


def _md_audit(audit: list[dict]) -> list[str]:
    out = ["## Apéndice — Audit trail",
           "| timestamp | tool | target | risk | decision | reason |",
           "|---|---|---|---|---|---|"]
    for e in audit:
        target = e.get("target_resolved") or e.get("target_raw", "")
        out.append(f"| {e.get('timestamp','')} | {e.get('tool','')} | {target} | "
                   f"{e.get('risk','')} | {e.get('decision','')} | {e.get('reason','')} |")
    return out


# ------------------------------------------------------------------------- html
def build_html_report(findings: list[Finding], *, target: str | None = None,
                      generated_at: datetime | None = None,
                      audit: list[dict] | None = None) -> str:
    e = html.escape
    s = summarize(findings)
    css = (
        "body{font-family:system-ui,sans-serif;margin:2rem;color:#222}"
        "h1{margin-bottom:0}.meta{color:#666}table{border-collapse:collapse}"
        "td,th{border:1px solid #ddd;padding:4px 8px}"
        ".finding{border-left:6px solid #ccc;padding:.5rem 1rem;margin:1rem 0;background:#fafafa}"
        ".sev-critical{border-color:#b00020}.sev-high{border-color:#d35400}"
        ".sev-medium{border-color:#c79100}.sev-low{border-color:#2e7d32}.sev-info{border-color:#607d8b}"
        ".badge{display:inline-block;padding:1px 6px;border-radius:3px;color:#fff;font-size:.8rem}"
        "pre{background:#272822;color:#f8f8f2;padding:.5rem;overflow:auto}"
    )
    parts = [
        "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>",
        "<title>Reporte de Pentest — Nexus</title>", f"<style>{css}</style></head><body>",
        "<h1>Reporte de Pentest — Nexus</h1>",
        f"<p class='meta'>Generado: {e(_ts(generated_at))} · Target: {e(target or 'varios')}</p>",
        f"<h2>Resumen ejecutivo</h2><table><tr><th>Total</th><td>{s['total']}</td></tr>",
    ]
    for sev in SEVERITY_ORDER:
        parts.append(f"<tr><th>{sev}</th><td>{s['by_severity'].get(sev, 0)}</td></tr>")
    parts.append("</table>")
    groups = group_by_owasp(findings)
    for g in _ordered_groups(groups):
        gf = sort_by_severity(groups[g])
        parts.append(f"<section><h2>{e(g)} — {len(gf)}</h2>")
        for f in gf:
            parts.append(_html_finding(f, e))
        parts.append("</section>")
    if not findings:
        parts.append("<p><em>Sin findings.</em></p>")
    if audit is not None:
        parts.append(_html_audit(audit, e))
    parts.append("</body></html>")
    return "".join(parts)


def _html_finding(f: Finding, e) -> str:
    color = _SEV_COLOR.get(f.severity, "#607d8b")
    raw = ""
    if f.raw_output:
        raw = (f"<details><summary>raw_output</summary><pre>"
               f"{e(json.dumps(f.raw_output, ensure_ascii=False))}</pre></details>")
    return (
        f"<article class='finding {severity_class(f.severity)}'>"
        f"<h3>{e(f.title)} <span class='badge' style='background:{color}'>{e(f.severity)}</span></h3>"
        f"<p class='meta'>Target: {e(f.target)} · {e(f.timestamp.isoformat())} · "
        f"OWASP: {e(', '.join(f.owasp_ref) or '—')}</p>"
        f"<p>{e(f.description)}</p>"
        f"<p><strong>Evidencia (proof-of-exploit):</strong></p>"
        f"<pre class='evidence'>{e(f.evidence or '(sin evidencia)')}</pre>"
        f"<p><strong>Remediación:</strong> {e(f.remediation or '—')}</p>{raw}</article>"
    )


def _html_audit(audit: list[dict], e) -> str:
    rows = "".join(
        f"<tr><td>{e(str(a.get('timestamp','')))}</td><td>{e(str(a.get('tool','')))}</td>"
        f"<td>{e(str(a.get('target_resolved') or a.get('target_raw','')))}</td>"
        f"<td>{e(str(a.get('risk','')))}</td><td>{e(str(a.get('decision','')))}</td>"
        f"<td>{e(str(a.get('reason','')))}</td></tr>" for a in audit)
    return ("<h2>Apéndice — Audit trail</h2><table><tr><th>timestamp</th><th>tool</th>"
            f"<th>target</th><th>risk</th><th>decision</th><th>reason</th></tr>{rows}</table>")
```

- [ ] **Step 4: Run → PASS**

Run: `pytest tests/test_report_generator.py -q`
Expected: PASS (11 tests).

- [ ] **Step 5: Lint/type + commit** (PowerShell)

Run: `ruff check src/nexus/reporting/generator.py tests/test_report_generator.py && mypy src/nexus/reporting/generator.py`
Expected: clean. (If mypy complains about the `e`/helper params without annotations, add `e: typing.Callable[[str], str]` and `audit: list[dict]`.)
```
git add src/nexus/reporting/generator.py tests/test_report_generator.py
git commit -m "feat(reporting): deterministic OWASP-grouped generator (md+html) + read_audit"
```

---

## Task 2: extend `writer.py` for `.html`

**Files:**
- Modify: `src/nexus/reporting/writer.py`
- Test: `tests/test_report_writer.py` (extend existing)

**Interfaces:**
- Produces: `build_report_filename(target, *, now=None, ext="md")`; `write_report_html(html, *, target, reports_dir=Path("./reports"), now=None) -> Path`.

- [ ] **Step 1: Add failing tests to `tests/test_report_writer.py`**

Append:
```python
def test_build_filename_html_ext():
    from datetime import datetime, timezone

    from nexus.reporting.writer import build_report_filename
    name = build_report_filename("http://127.0.0.1:3000", now=datetime(2026, 6, 22, 1, 2, 3, tzinfo=timezone.utc), ext="html")
    assert name.endswith(".html")
    assert name == "2026-06-22T010203Z-127-0-0-1-3000.html"


def test_build_filename_default_md_unchanged():
    from datetime import datetime, timezone

    from nexus.reporting.writer import build_report_filename
    name = build_report_filename("http://127.0.0.1:3000", now=datetime(2026, 6, 22, 1, 2, 3, tzinfo=timezone.utc))
    assert name.endswith(".md")


def test_write_report_html(tmp_path):
    from nexus.reporting.writer import write_report_html
    p = write_report_html("<html></html>", target="http://127.0.0.1:3000", reports_dir=tmp_path)
    assert p.suffix == ".html"
    assert p.read_text(encoding="utf-8").startswith("<html>")
```

- [ ] **Step 2: Run → FAIL**

Run: `pytest tests/test_report_writer.py -q`
Expected: FAIL (build_report_filename has no `ext`; write_report_html missing).

- [ ] **Step 3: Edit `writer.py`**

Change `build_report_filename` signature + the `name` line:
```python
def build_report_filename(target: str, *, now: datetime | None = None, ext: str = "md") -> str:
    ...
    ts = _format_timestamp(now)
    slug = _slug_target(target)
    name = f"{ts}-{slug}.{ext}"
    return _WINDOWS_UNSAFE_RE.sub("-", name)
```
(Keep the docstring; update the example/extension note.)

Add a sibling after `write_report`:
```python
def write_report_html(
    html: str,
    *,
    target: str,
    reports_dir: Path | str = Path("./reports"),
    now: datetime | None = None,
) -> Path:
    """Guarda `html` en `reports_dir/<nombre>.html` (mismo naming Windows-safe)."""
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    filename = build_report_filename(target, now=now, ext="html")
    path = reports_dir / filename
    body = html if html.endswith("\n") else html + "\n"
    path.write_text(body, encoding="utf-8", newline="\n")
    return path.resolve()
```
Do NOT change `write_report`'s signature or its `.md` default.

- [ ] **Step 4: Run → PASS**

Run: `pytest tests/test_report_writer.py -q`
Expected: PASS (existing + 3 new).

- [ ] **Step 5: Lint/type + commit** (PowerShell)

Run: `ruff check src/nexus/reporting/writer.py && mypy src/nexus/reporting/writer.py`
```
git add src/nexus/reporting/writer.py tests/test_report_writer.py
git commit -m "feat(reporting): writer .html support (ext param + write_report_html)"
```

---

## Task 3: report tools (`report_markdown`, `report_html`)

**Files:**
- Create: `src/nexus/tools/report/__init__.py`, `src/nexus/tools/report/tool.py`
- Test: `tests/test_report_tools.py`

**Interfaces:**
- Consumes: generator (Task 1), writer (Task 2), `nexus.storage.{list_all, make_engine}`.
- Produces: `@tool report_markdown() -> str`, `report_html() -> str` (no guard); return JSON `{"path","count","by_severity","by_owasp"}` (or `error`).

- [ ] **Step 1: Write `tests/test_report_tools.py` (failing)**

```python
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
```

- [ ] **Step 2: Run → FAIL**

Run: `pytest tests/test_report_tools.py -q`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement the tools**

`src/nexus/tools/report/__init__.py`:
```python
"""Tools de reporting: report_markdown / report_html (sin @guard — leen DB, escriben fichero)."""
from nexus.tools.report.tool import report_html, report_markdown

__all__ = ["report_html", "report_markdown"]
```

`src/nexus/tools/report/tool.py`:
```python
"""@tool report_markdown / report_html. NO @guard: leen la DB y escriben un
fichero local — no son acciones de red contra un target (ver design D-006)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from agent_framework import tool

from nexus.models.finding import Finding
from nexus.reporting.generator import build_html_report, build_markdown_report, summarize
from nexus.reporting.writer import write_report, write_report_html
from nexus.storage import list_all, make_engine

_REPORTS_DIR = Path("./reports")


def _representative_target(findings: list[Finding]) -> str:
    return findings[0].target if findings else "all"


def _generate(builder: Callable[..., str], writer: Callable[..., Path]) -> str:
    try:
        engine = make_engine()
        findings = list_all(engine)
    except Exception as ex:  # noqa: BLE001
        return json.dumps({"path": None, "count": 0, "by_severity": {}, "by_owasp": {},
                           "error": f"{type(ex).__name__}: {ex}"}, ensure_ascii=False)
    now = datetime.now(timezone.utc)
    body = builder(findings, generated_at=now)
    try:
        path = writer(body, target=_representative_target(findings),
                      reports_dir=_REPORTS_DIR, now=now)
    except Exception as ex:  # noqa: BLE001
        return json.dumps({"path": None, "count": len(findings), "by_severity": {},
                           "by_owasp": {}, "error": f"{type(ex).__name__}: {ex}"},
                          ensure_ascii=False)
    s = summarize(findings)
    payload: dict[str, Any] = {"path": str(path), "count": s["total"],
                               "by_severity": s["by_severity"], "by_owasp": s["by_owasp"]}
    return json.dumps(payload, ensure_ascii=False)


@tool(approval_mode="never_require")
def report_markdown() -> str:
    """Genera el reporte markdown OWASP de TODOS los findings de la DB y lo escribe a ./reports/.

    Devuelve JSON con la ruta del fichero y los counts. USO local: no toca la red.
    """
    return _generate(build_markdown_report, write_report)


@tool(approval_mode="never_require")
def report_html() -> str:
    """Genera el reporte HTML OWASP de TODOS los findings de la DB y lo escribe a ./reports/.

    Devuelve JSON con la ruta del fichero y los counts. USO local: no toca la red.
    """
    return _generate(build_html_report, write_report_html)
```

> Note: the test patches `tool_module.make_engine`, `list_all`, and `_REPORTS_DIR`. `_generate` reads `_REPORTS_DIR` at call time (module global) so the patch applies. `make_engine`/`list_all` are module-level names → patchable.

- [ ] **Step 4: Run → PASS**

Run: `pytest tests/test_report_tools.py -q`
Expected: PASS (3 tests).

- [ ] **Step 5: Lint/type + commit** (PowerShell)

Run: `ruff check src/nexus/tools/report tests/test_report_tools.py && mypy src/nexus/tools/report`
```
git add src/nexus/tools/report tests/test_report_tools.py
git commit -m "feat(reporting): report_markdown + report_html tools (unguarded, DB->file)"
```

---

## Task 4: ReportAgent wiring + `nexus report` CLI

**Files:**
- Modify: `src/nexus/agents/reporter.py` (add 2 tools + INSTRUCTIONS)
- Modify: `src/nexus/__main__.py` (add `report` command)
- Test: `tests/test_cli_report.py`, and confirm `tests/test_fase2_agents.py` still passes.

**Interfaces:**
- Consumes: the report tools (Task 3), generator + writer (Tasks 1-2), `read_audit`.

- [ ] **Step 1: Read `src/nexus/__main__.py`** to see the Typer `app`, the `console`, the imports (`write_report`, `list_all`, `make_engine`, `CONFIG`), and an existing command (e.g. `findings list`) to mirror style.

- [ ] **Step 2: Write `tests/test_cli_report.py` (failing)**

```python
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
```

> Adjust the `monkeypatch.setattr(cli, "make_engine"/"list_all", ...)` targets to the actual names imported in `__main__.py` (it already imports `from nexus.storage import list_all, make_engine`). If `__main__` imports them differently, patch the names it actually binds.

- [ ] **Step 3: Run → FAIL**

Run: `pytest tests/test_cli_report.py -q`
Expected: FAIL (no `report` command).

- [ ] **Step 4: Add the `report` command to `__main__.py`**

Add imports at top if missing: `from nexus.reporting.generator import build_html_report, build_markdown_report, read_audit` and `from nexus.reporting.writer import write_report, write_report_html`. Then:
```python
@app.command()
def report(
    audit: bool = typer.Option(False, "--audit", help="Adjunta apéndice del audit-trail (prueba HITL)."),
    reports_dir: Path = typer.Option(Path("./reports"), "--reports-dir", help="Carpeta destino."),
) -> None:
    """Genera el reporte OWASP (markdown + HTML) de los findings en la DB."""
    findings = list_all(make_engine())
    if not findings:
        console.print("[yellow]Sin findings en la DB. Nada que reportar.[/yellow]")
        return
    audit_entries = read_audit(CONFIG.audit_path) if audit else None
    now = datetime.now(timezone.utc)
    md = build_markdown_report(findings, generated_at=now, audit=audit_entries)
    html_body = build_html_report(findings, generated_at=now, audit=audit_entries)
    target = findings[0].target
    md_path = write_report(md, target=target, reports_dir=reports_dir, now=now)
    html_path = write_report_html(html_body, target=target, reports_dir=reports_dir, now=now)
    console.print(f"[green]Markdown:[/green] {md_path}")
    console.print(f"[green]HTML:[/green]     {html_path}")
```
(Ensure `Path`, `typer`, `datetime`/`timezone`, `CONFIG`, `console` are imported — they already are for other commands; add `datetime, timezone` if missing.)

- [ ] **Step 5: Run → PASS**

Run: `pytest tests/test_cli_report.py -q`
Expected: PASS (2 tests).

- [ ] **Step 6: Wire the ReportAgent** — `src/nexus/agents/reporter.py`

Add `from nexus.tools.report import report_html, report_markdown`. Add both to `tools=[...]` (next to `findings_query`). Rewrite INSTRUCTIONS point 2/3: the agent should (1) `findings_query` to review, (2) call `report_markdown` and `report_html` to persist the canonical report, (3) report the returned paths + a short summary. Remove "próximamente". Keep "NO handoff".

- [ ] **Step 7: Confirm agent construction still passes**

Run: `pytest tests/test_fase2_agents.py -q`
Expected: PASS (ReportAgent now has 3 tools).

- [ ] **Step 8: Full suite + lint + commit** (PowerShell)

Run: `pytest -q && ruff check . && mypy src/nexus/reporting src/nexus/tools/report`
Expected: all green. Report literal output.
```
git add src/nexus/agents/reporter.py src/nexus/__main__.py tests/test_cli_report.py
git commit -m "feat(reporting): wire report tools into ReportAgent + nexus report CLI (--audit)"
```

---

## Self-Review (plan author)

**Spec coverage (D-NNN → task):**
- D-001 pure generator same-signature renderers → Task 1. ✓
- D-002 OWASP grouping + order + summary → Task 1 (group_by_owasp/_ordered_groups/sort_by_severity/summarize). ✓
- D-003 per-finding evidence package + raw_output optional → Task 1 (_md_finding/_html_finding). ✓
- D-004 HTML self-contained + html.escape all → Task 1 (build_html_report, test_html_escapes_injection). ✓
- D-005 writer ext + write_report_html, backward-compat → Task 2. ✓
- D-006 report tools no @guard, JSON return, error path → Task 3. ✓
- D-007 ReportAgent wiring + INSTRUCTIONS → Task 4 Step 6. ✓
- D-008 nexus report --audit + read_audit → Task 1 (read_audit) + Task 4 (command). ✓

**Placeholder scan:** full code for generator/writer/tools/CLI + tests. The two "adjust patch target to actual import name" notes (Task 3/4) are concrete integration instructions (the names exist: `__main__` imports `list_all, make_engine`), not placeholders.

**Type consistency:** generator signatures identical for md/html; `read_audit(path)->list[dict]`; `build_report_filename(..., ext="md")`; `write_report_html(...)->Path`; tools return JSON string, tested via `.func` (FunctionTool); `_REPORTS_DIR` patch seam in tools matches the test. `summarize` keys (`total/by_severity/by_owasp`) consistent across generator + tools + CLI. CLI patches `cli.make_engine`/`cli.list_all` (the names `__main__` binds).
