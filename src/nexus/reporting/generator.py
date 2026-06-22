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
from typing import Any, Callable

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


def summarize(findings: list[Finding]) -> dict[str, Any]:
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


def read_audit(path: Path) -> list[dict[str, Any]]:
    """Lee el audit JSONL best-effort. Fichero ausente -> []. Nunca lanza."""
    try:
        raw = path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError):
        return []
    out: list[dict[str, Any]] = []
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
                          audit: list[dict[str, Any]] | None = None) -> str:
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


def _md_audit(audit: list[dict[str, Any]]) -> list[str]:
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
                      audit: list[dict[str, Any]] | None = None) -> str:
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


def _html_finding(f: Finding, e: Callable[[str], str]) -> str:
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


def _html_audit(audit: list[dict[str, Any]], e: Callable[[str], str]) -> str:
    rows = "".join(
        f"<tr><td>{e(str(a.get('timestamp','')))}</td><td>{e(str(a.get('tool','')))}</td>"
        f"<td>{e(str(a.get('target_resolved') or a.get('target_raw','')))}</td>"
        f"<td>{e(str(a.get('risk','')))}</td><td>{e(str(a.get('decision','')))}</td>"
        f"<td>{e(str(a.get('reason','')))}</td></tr>" for a in audit)
    return ("<h2>Apéndice — Audit trail</h2><table><tr><th>timestamp</th><th>tool</th>"
            f"<th>target</th><th>risk</th><th>decision</th><th>reason</th></tr>{rows}</table>")
