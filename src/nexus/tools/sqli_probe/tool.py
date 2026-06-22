"""Wrapper @tool de sqli_probe para Agent Framework.

El LLM sólo ve `sqli_probe(url, method, body_json, time_threshold, sleep_duration)`.
Internamente:
- Llama a `core.probe(...)` con los kwargs traducidos.
- Persiste los findings en la DB (best effort — si falla, devolvemos en
  "persist_error" pero no propagamos excepción al LLM).
- Serializa a JSON con resumen por severidad, igual que http_probe.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from agent_framework import tool

from nexus.models.finding import Finding
from nexus.safety import Risk, guard
from nexus.storage import make_engine, save_many
from nexus.tools.sqli_probe.core import probe


def _count_by_severity(findings: list[Finding]) -> dict[str, int]:
	return dict(Counter(f.severity for f in findings))


@tool(approval_mode="never_require")
@guard(risk=Risk.ACTIVE)
def sqli_probe(
	url: str,
	method: str = "GET",
	body_json: str | None = None,
	time_threshold: float = 4.0,
	sleep_duration: int = 5,
) -> str:
	"""Detecta SQL Injection (error/boolean/time-based) contra un endpoint.

	USO SÓLO EN LAB AISLADO (127.0.0.1).

	Fuzzea automáticamente TODOS los parámetros de query string y TODOS los
	campos string top-level del body JSON. Inyecta un parámetro a la vez,
	el resto se envía con su valor original como baseline.

	Args:
		url: URL del target, opcionalmente con query string. P. ej.
			"http://127.0.0.1:3000/rest/products/search?q=apple".
		method: "GET" o "POST". Case-insensitive.
		body_json: body JSON como STRING (el LLM no puede pasar dicts
			directamente por el schema de @tool). Ejemplo:
			'{"email": "test@test.com", "password": "test"}'. None o "" = sin body.
		time_threshold: segundos para considerar un SLEEP como exitoso.
			Default 4s — suficiente contra `SLEEP(5)` y margen para no
			confundir con un servidor lento.
		sleep_duration: N usado en `SLEEP(N)`. Debe ser >= time_threshold
			más un margen pequeño. Default 5.

	Returns:
		JSON con:
			{
			  "target": "...",
			  "method": "...",
			  "count": N,
			  "by_severity": {...},
			  "findings": [...],
			  "persist_error": "..."  // sólo si la escritura a DB falló
			  "error": "..."          // sólo si probe() explotó
			}
	"""
	# Parse del body JSON. Si viene vacío tratamos como None.
	body: dict[str, Any] | None = None
	if body_json:
		try:
			parsed = json.loads(body_json)
			if isinstance(parsed, dict):
				body = parsed
			# Si el LLM nos pasa una lista o primitive lo ignoramos — no
			# tenemos cómo inyectar en algo que no es dict de pares k:v.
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
