"""Persistencia de findings en SQLite (SQLAlchemy Core).

Re-exporta la API pública del módulo para que el resto del código haga:

	from nexus.storage import make_engine, save_many, list_by_target
"""

from nexus.storage.db import make_engine
from nexus.storage.repo import (
	clear,
	list_all,
	list_by_severity,
	list_by_target,
	list_findings,
	save_many,
)
from nexus.storage.schema import findings, metadata

__all__ = [
	"clear",
	"findings",
	"list_all",
	"list_by_severity",
	"list_by_target",
	"list_findings",
	"make_engine",
	"metadata",
	"save_many",
]
