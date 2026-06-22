"""Wrapper @tool de dir_brute para Agent Framework.

El LLM sólo ve `dir_brute(url: str) -> str`. Internamente:
- Llama a `core.brute(url)` con la wordlist embebida.
- Persiste findings en la DB (best-effort).
- Serializa a JSON con resumen por severidad.
"""

from __future__ import annotations

import json
from collections import Counter

from agent_framework import tool

from nexus.models.finding import Finding
from nexus.safety import Risk, guard
from nexus.storage import make_engine, save_many
from nexus.tools.dir_brute.core import brute


def _count_by_severity(findings: list[Finding]) -> dict[str, int]:
	return dict(Counter(f.severity for f in findings))


@tool(approval_mode="never_require")
@guard(risk=Risk.RECON)
def dir_brute(url: str) -> str:
	"""Brute-force de directorios con wordlist embebida (~100 paths).

	Útil para descubrir `.env`, `.git/`, paneles admin, dumps de DB, etc.
	USO SÓLO EN LAB AISLADO.

	Args:
		url: URL base del target (p. ej. "http://127.0.0.1:3000").

	Returns:
		JSON con:
		{
		  "target": "...",
		  "count": N,
		  "by_severity": {...},
		  "findings": [...]
		}
	"""
	findings = brute(url)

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
