"""Wrapper @tool de nmap para Agent Framework.

Responsabilidades del wrapper (NO de core.py):
- Exponer la función como tool invocable por el LLM (`@tool`).
- Persistir los findings producidos a la DB (best-effort).
- Serializar la respuesta a JSON legible para el modelo, con un resumen por
  severidad (lo que el LLM necesita para decidir el siguiente paso).

El LLM SÓLO ve `nmap_quick_scan(target: str) -> str`. Ni `ports`, ni `timing`,
ni engines. Todo lo demás se decide aquí o en core.py.
"""

from __future__ import annotations

import json
from collections import Counter

from agent_framework import tool

from nexus.models.finding import Finding
from nexus.safety import Risk, guard
from nexus.storage import make_engine, save_many
from nexus.tools.nmap.core import scan


def _count_by_severity(findings: list[Finding]) -> dict[str, int]:
	"""Cuenta findings por severidad en un dict `{'high': 2, 'info': 5, ...}`."""
	return dict(Counter(f.severity for f in findings))


@tool(approval_mode="never_require")
@guard(risk=Risk.RECON)
def nmap_quick_scan(target: str) -> str:
	"""Escanea los top-100 puertos TCP del target y devuelve findings JSON.

	USO SÓLO EN LAB AISLADO. No invocar contra sistemas en producción ni
	contra sistemas ajenos.

	Args:
		target: hostname o IP a escanear (p. ej. "127.0.0.1").

	Returns:
		Un JSON con la forma:
		{
		  "target": "127.0.0.1",
		  "count": 3,
		  "by_severity": {"high": 1, "info": 2},
		  "findings": [{ "id": "...", "tool": "nmap", "severity": "high", ...}, ...]
		}
	"""
	findings = scan(target)

	# Persistencia best-effort: si la DB falla no rompemos el tool-call.
	persist_error: str | None = None
	if findings:
		try:
			engine = make_engine()
			save_many(engine, findings)
		except Exception as ex:  # noqa: BLE001 - queremos capturar cualquier fallo
			persist_error = f"{type(ex).__name__}: {ex}"

	payload: dict = {
		"target": target,
		"count": len(findings),
		"by_severity": _count_by_severity(findings),
		"findings": [f.to_dict() for f in findings],
	}
	if not findings:
		payload["summary"] = f"Sin puertos abiertos visibles en {target}."
	if persist_error:
		payload["persist_error"] = persist_error

	return json.dumps(payload, ensure_ascii=False)
