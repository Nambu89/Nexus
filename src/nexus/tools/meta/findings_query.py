"""Tool `findings_query` — consulta findings previos desde los agents.

Clave de Fase 2: los agents del Workflow Handoff comparten contexto NO
pasándose payloads enormes en el chat, sino consultando la DB de findings
a través de esta tool. Cualquiera de los 5 agents (Triage / Web / Creds
/ Network / Reporter) la lleva en su toolbelt.

Por qué vive en `tools/meta/` y no en cada agent: es stateless, no depende
de red externa, y la lógica es idéntica para todos. Un único sitio que
testear, un único lugar donde tocar si cambia el schema.

Contrato con el LLM:
- Input: filtros opcionales (target, severity, tool) + limit.
- Output: JSON con `count` y `findings` (lista de dicts).

El LLM no ve el Engine ni la query SQL — sólo la API de alto nivel.
"""

from __future__ import annotations

import json
from typing import Literal

from agent_framework import tool

from nexus.storage import list_findings, make_engine


# Duplicado del Literal Severity de models.finding. Lo redefino aquí para
# que el schema de la tool sea explícito ante el LLM (documentación en el
# prompt vía type hints) y para no acoplar el wrapper al módulo de modelos.
Severity = Literal["critical", "high", "medium", "low", "info"]


@tool(approval_mode="never_require")
def findings_query(
	target: str | None = None,
	severity: Severity | None = None,
	tool_name: str | None = None,
	limit: int = 20,
) -> str:
	"""Consulta findings previos almacenados por otras tools/agents.

	Usa esta tool para saber qué ha descubierto ya el equipo antes de lanzar
	nuevos escaneos. Todos los agents del pentest comparten la misma DB.

	Args:
		target: filtra por target exacto (p. ej. "http://127.0.0.1:3000").
			None = cualquier target.
		severity: "critical" | "high" | "medium" | "low" | "info". None =
			cualquier severidad.
		tool_name: filtra por tool que generó el finding (p. ej. "nmap",
			"http_probe", "dir_brute"). None = cualquier tool.
		limit: máximo de findings a devolver. Default 20, clamp interno a
			[1, 500].

	Returns:
		JSON con la forma:
		{
		  "count": N,
		  "filters": {"target": ..., "severity": ..., "tool": ..., "limit": N},
		  "findings": [{id, tool, category, severity, title, target, ...}]
		}
	"""
	# Best-effort: si la DB no existe aún (primer arranque), devolvemos count=0
	# en vez de propagar la excepción al LLM.
	try:
		engine = make_engine()
		rows = list_findings(
			engine,
			target=target,
			severity=severity,
			tool=tool_name,
			limit=limit,
		)
	except Exception as ex:  # noqa: BLE001 - el LLM necesita saberlo, no crashear
		return json.dumps(
			{
				"count": 0,
				"error": f"{type(ex).__name__}: {ex}",
				"findings": [],
			},
			ensure_ascii=False,
		)

	payload = {
		"count": len(rows),
		"filters": {
			"target": target,
			"severity": severity,
			"tool": tool_name,
			"limit": limit,
		},
		"findings": [f.to_dict() for f in rows],
	}
	return json.dumps(payload, ensure_ascii=False, default=str)
