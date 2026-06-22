"""Wrapper @tool de command_injection para Agent Framework.

El LLM sólo ve `command_injection(url, method, body_json, time_threshold, sleep_duration)`.
Internamente:
- Llama a `core.probe(...)` con los kwargs traducidos.
- Persiste los findings en la DB (best effort — si falla, devolvemos en
  "persist_error" pero no propagamos excepción al LLM).
- Serializa a JSON con resumen por severidad, igual que sqli_probe.

Risk.EXPLOIT → aprobación humana SIEMPRE (approval_mode="always_require").
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from agent_framework import tool

from nexus.models.finding import Finding
from nexus.safety import Risk, guard
from nexus.storage import make_engine, save_many
from nexus.tools.command_injection.core import probe


def _count_by_severity(findings: list[Finding]) -> dict[str, int]:
    return dict(Counter(f.severity for f in findings))


@tool(approval_mode="always_require")
@guard(risk=Risk.EXPLOIT)
def command_injection(
    url: str,
    method: str = "GET",
    body_json: str | None = None,
    time_threshold: float = 4.0,
    sleep_duration: int = 5,
) -> str:
    """Prueba RCE (in-band echo + blind sleep) con marcador benigno. EXPLOIT -> HITL.

    USO SOLO EN LAB AISLADO.

    Marcadores benignos: `echo <token>$((6*7))` (in-band) y `sleep <N>` (blind).
    Nunca ejecuta comandos arbitrarios. Requiere aprobacion humana.

    Args:
        url: URL del target (con query string opcional).
        method: "GET" o "POST".
        body_json: body JSON como STRING. None/"" = sin body.
        time_threshold: segundos para confirmar blind delay. Default 4.0.
        sleep_duration: N para `sleep <N>`. Default 5.
    """
    # Parse del body JSON. Si viene vacío tratamos como None.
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
                    "error": f"body_json no es JSON válido: {ex}",
                },
                ensure_ascii=False,
            )

    # Ejecución del probe — cualquier fallo interno lo devolvemos como JSON
    # con "error". NUNCA propagamos excepción al LLM.
    try:
        findings = probe(
            url,
            method=method,
            body=body,
            time_threshold=time_threshold,
            sleep_duration=sleep_duration,
        )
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

    # Persistencia best-effort.
    persist_error: str | None = None
    if findings:
        try:
            engine = make_engine()
            save_many(engine, findings)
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
