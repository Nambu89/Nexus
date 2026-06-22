"""Esquema SQLAlchemy Core de la tabla `findings`.

Usamos Core (no ORM) porque:
- Una sola tabla, sin relaciones.
- Queries simples; el overhead de una capa ORM no aporta nada aquí.
- Más fácil de testear y de leer para quien no conozca SQLAlchemy a fondo.

La tabla es un espejo 1-a-1 del dataclass `Finding` de `nexus.models.finding`,
con los campos de tipo `list`/`dict` serializados a JSON como `Text`.
"""

from __future__ import annotations

from sqlalchemy import (
	Column,
	DateTime,
	Float,
	MetaData,
	String,
	Table,
	Text,
)

metadata = MetaData()

findings = Table(
	"findings",
	metadata,
	Column("id", String(36), primary_key=True),
	Column("tool", String(64), nullable=False, index=True),
	Column("category", String(64), nullable=False, index=True),
	Column("severity", String(16), nullable=False, index=True),
	Column("cvss", Float, nullable=True),
	Column("title", Text, nullable=False),
	Column("description", Text, nullable=False),
	Column("evidence", Text, nullable=False, default=""),
	Column("target", String(256), nullable=False, index=True),
	# `owasp_ref` es list[str] y `raw_output` es dict → JSON serializado.
	Column("owasp_ref", Text, nullable=False, default="[]"),
	Column("remediation", Text, nullable=False, default=""),
	Column("timestamp", DateTime(timezone=True), nullable=False, index=True),
	Column("raw_output", Text, nullable=False, default="{}"),
)
