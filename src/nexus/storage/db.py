"""Factoría de engine SQLite para el store de findings.

Uso típico en producción:

	from nexus.storage import make_engine
	engine = make_engine()  # usa CONFIG.db_path

Uso en tests:

	engine = make_engine(":memory:")

El engine creado invoca `metadata.create_all(engine)` de forma idempotente,
así que el primer uso sobre una ruta nueva crea la tabla automáticamente.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from nexus.config import CONFIG
from nexus.storage.schema import metadata


def make_engine(db_path: Path | str | None = None, *, echo: bool = False) -> Engine:
	"""Crea un engine SQLite y asegura que existan las tablas.

	Args:
		db_path: ruta al archivo SQLite. Acepta:
			- None (default)  → usa `CONFIG.db_path`.
			- ":memory:"      → base in-memory (útil para tests).
			- Path / str real → archivo en disco (se crea si no existe).
		echo: si True, imprime por stdout el SQL generado (debug).

	Returns:
		Un `sqlalchemy.engine.Engine` listo para usar con `with engine.begin()`.
	"""
	resolved: str
	if db_path is None:
		resolved = f"sqlite:///{Path(CONFIG.db_path).resolve()}"
	elif str(db_path) == ":memory:":
		resolved = "sqlite:///:memory:"
	else:
		resolved = f"sqlite:///{Path(db_path).resolve()}"

	engine = create_engine(resolved, echo=echo, future=True)
	metadata.create_all(engine)
	return engine
