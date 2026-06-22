"""Repositorio de findings (CRUD sobre la tabla `findings`).

Las funciones son libres (no una clase) porque el "estado" es el propio
`Engine`, que se pasa como primer argumento — patrón muy común y simple.

Mapeo dict<->Finding:
- `owasp_ref` (list[str]) y `raw_output` (dict) se serializan a JSON en
  columnas Text para no depender de JSONB (que SQLite no tiene como tipo
  nativo) ni de los tipos `JSON` de SQLAlchemy (añaden magia que aquí sobra).
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import cast

from sqlalchemy import select
from sqlalchemy.engine import Engine

from nexus.models.finding import Finding, Severity
from nexus.storage.schema import findings


def save_many(engine: Engine, items: Iterable[Finding]) -> int:
	"""Inserta una lista de findings. Devuelve cuántos filas se insertaron."""
	rows: list[dict] = []
	for f in items:
		rows.append(
			{
				"id": f.id,
				"tool": f.tool,
				"category": f.category,
				"severity": f.severity,
				"cvss": f.cvss,
				"title": f.title,
				"description": f.description,
				"evidence": f.evidence,
				"target": f.target,
				"owasp_ref": json.dumps(f.owasp_ref),
				"remediation": f.remediation,
				"timestamp": f.timestamp,
				"raw_output": json.dumps(f.raw_output),
			}
		)
	if not rows:
		return 0
	with engine.begin() as conn:
		conn.execute(findings.insert(), rows)
	return len(rows)


def _row_to_finding(row) -> Finding:
	"""Deserializa una fila SQLAlchemy a Finding."""
	return Finding(
		id=row.id,
		tool=row.tool,
		category=row.category,
		severity=cast(Severity, row.severity),
		cvss=row.cvss,
		title=row.title,
		description=row.description,
		evidence=row.evidence,
		target=row.target,
		owasp_ref=json.loads(row.owasp_ref),
		remediation=row.remediation,
		timestamp=row.timestamp,
		raw_output=json.loads(row.raw_output),
	)


def list_all(engine: Engine) -> list[Finding]:
	"""Todos los findings, más reciente primero."""
	with engine.connect() as conn:
		result = conn.execute(
			select(findings).order_by(findings.c.timestamp.desc())
		)
		return [_row_to_finding(r) for r in result]


def list_by_target(engine: Engine, target: str) -> list[Finding]:
	"""Findings de un target concreto, más reciente primero."""
	with engine.connect() as conn:
		result = conn.execute(
			select(findings)
			.where(findings.c.target == target)
			.order_by(findings.c.timestamp.desc())
		)
		return [_row_to_finding(r) for r in result]


def list_by_severity(engine: Engine, severity: Severity) -> list[Finding]:
	"""Findings filtrados por severidad, más reciente primero."""
	with engine.connect() as conn:
		result = conn.execute(
			select(findings)
			.where(findings.c.severity == severity)
			.order_by(findings.c.timestamp.desc())
		)
		return [_row_to_finding(r) for r in result]


def list_findings(
	engine: Engine,
	*,
	target: str | None = None,
	severity: Severity | None = None,
	tool: str | None = None,
	limit: int = 20,
) -> list[Finding]:
	"""Consulta flexible con cualquier combinación de filtros.

	Devuelve findings más recientes primero, hasta `limit`. Pensado para
	usarse desde la tool `findings_query`, que expone esta misma API al
	LLM para que los agentes compartan contexto a través de la DB.

	Args:
		engine: engine SQLAlchemy ya inicializado.
		target: filtra por target exacto (post-normalize). None = cualquier.
		severity: filtra por severidad (critical/high/medium/low/info).
		tool: filtra por tool que generó el finding (p. ej. "nmap").
		limit: máximo de filas a devolver. Clamped a [1, 500].

	Returns:
		Lista de `Finding` ordenada por timestamp desc.
	"""
	# Clamp defensivo — findings_query expone `limit` al LLM y no queremos
	# que una alucinación del modelo pida 10_000 filas.
	limit = max(1, min(int(limit), 500))

	stmt = select(findings).order_by(findings.c.timestamp.desc()).limit(limit)
	if target is not None:
		stmt = stmt.where(findings.c.target == target)
	if severity is not None:
		stmt = stmt.where(findings.c.severity == severity)
	if tool is not None:
		stmt = stmt.where(findings.c.tool == tool)

	with engine.connect() as conn:
		result = conn.execute(stmt)
		return [_row_to_finding(r) for r in result]


def clear(engine: Engine) -> int:
	"""Vacía la tabla. Devuelve cuántas filas había antes."""
	with engine.begin() as conn:
		result = conn.execute(findings.delete())
		return result.rowcount or 0
