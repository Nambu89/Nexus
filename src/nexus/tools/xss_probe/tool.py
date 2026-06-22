"""Wrapper @tool de xss_probe."""
from __future__ import annotations

import json
from collections import Counter
from typing import Any

from agent_framework import tool

from nexus.models.finding import Finding
from nexus.safety import Risk, guard
from nexus.storage import make_engine, save_many
from nexus.tools.xss_probe.core import probe


def _count_by_severity(findings: list[Finding]) -> dict[str, int]:
    return dict(Counter(f.severity for f in findings))


@tool(approval_mode="never_require")
@guard(risk=Risk.ACTIVE)
def xss_probe(url: str, method: str = "GET", body_json: str | None = None) -> str:
    """Detecta XSS reflejado fuzzeando query params + campos string del body JSON.

    USO SÓLO EN LAB AISLADO.

    Args:
        url: URL del target (con query string opcional).
        method: "GET" o "POST".
        body_json: body JSON como STRING. None/"" = sin body.
    """
    body: dict[str, Any] | None = None
    if body_json:
        try:
            parsed = json.loads(body_json)
            if isinstance(parsed, dict):
                body = parsed
        except json.JSONDecodeError as ex:
            return json.dumps(
                {
                    "target": url,
                    "method": method,
                    "count": 0,
                    "findings": [],
                    "error": f"body_json inválido: {ex}",
                },
                ensure_ascii=False,
            )
    try:
        findings = probe(url, method=method, body=body)
    except Exception as ex:  # noqa: BLE001
        return json.dumps(
            {
                "target": url,
                "method": method,
                "count": 0,
                "findings": [],
                "error": f"{type(ex).__name__}: {ex}",
            },
            ensure_ascii=False,
        )

    persist_error: str | None = None
    if findings:
        try:
            save_many(make_engine(), findings)
        except Exception as ex:  # noqa: BLE001
            persist_error = f"{type(ex).__name__}: {ex}"

    payload: dict[str, Any] = {
        "target": url,
        "method": method.upper(),
        "count": len(findings),
        "by_severity": _count_by_severity(findings),
        "findings": [f.to_dict() for f in findings],
    }
    if persist_error:
        payload["persist_error"] = persist_error
    return json.dumps(payload, ensure_ascii=False)
