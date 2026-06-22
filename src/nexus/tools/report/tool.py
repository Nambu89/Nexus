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
