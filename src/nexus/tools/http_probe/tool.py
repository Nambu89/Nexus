"""Wrapper @tool de http_probe para Agent Framework.

El LLM sólo ve `http_probe(url: str) -> str`. Internamente el wrapper:
- Llama a `core.probe(url)` → list[Finding].
- Los persiste en la DB (best effort).
- Serializa a JSON con un resumen por severidad.
"""

from __future__ import annotations

import json
from collections import Counter

from agent_framework import tool

from nexus.models.finding import Finding
from nexus.safety import Risk, guard
from nexus.storage import make_engine, save_many
from nexus.tools.http_probe.core import probe


def _count_by_severity(findings: list[Finding]) -> dict[str, int]:
	return dict(Counter(f.severity for f in findings))


@tool(approval_mode="never_require")
@guard(risk=Risk.RECON)
def http_probe(url: str) -> str:
	"""Hace GET a la URL y devuelve findings JSON sobre headers, cookies y stack.

	USO SÓLO EN LAB AISLADO.

	Args:
		url: URL completa del target (p. ej. "http://127.0.0.1:3000").

	Returns:
		JSON con:
		{
		  "target": "...",
		  "count": N,
		  "by_severity": {...},
		  "findings": [...]
		}
	"""
	findings = probe(url)

	persist_error: str | None = None
	if findings:
		try:
			engine = make_engine()
			save_many(engine, findings)
		except Exception as ex:  # noqa: BLE001
			persist_error = f"{type(ex).__name__}: {ex}"

	payload: dict = {
		"target": url,
		"count": len(findings),
		"by_severity": _count_by_severity(findings),
		"findings": [f.to_dict() for f in findings],
	}
	if persist_error:
		payload["persist_error"] = persist_error
	return json.dumps(payload, ensure_ascii=False)
