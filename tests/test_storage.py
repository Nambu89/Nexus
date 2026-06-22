"""Tests de persistencia SQLite para Findings.

Todos los tests usan una DB in-memory aislada vía fixture `engine`, así que:
- No hay efectos secundarios entre tests.
- No tocan `findings.db` real en disco.
- Son muy rápidos (<100ms en total).

Ejecución:
	pytest tests/test_storage.py -v
"""

from __future__ import annotations

import pytest

from nexus.models.finding import Finding
from nexus.storage import (
	clear,
	list_all,
	list_by_severity,
	list_by_target,
	make_engine,
	save_many,
)


@pytest.fixture
def engine():
	"""Engine SQLite in-memory limpio por test."""
	return make_engine(":memory:")


def _make_finding(**overrides) -> Finding:
	"""Factoría con defaults razonables; sobreescribir sólo lo relevante al test."""
	defaults = {
		"tool": "nmap",
		"category": "network",
		"severity": "info",
		"title": "Puerto abierto",
		"description": "Puerto 80/tcp abierto con servicio http",
		"target": "127.0.0.1",
	}
	defaults.update(overrides)
	return Finding(**defaults)


def test_save_empty_list_returns_zero(engine):
	assert save_many(engine, []) == 0
	assert list_all(engine) == []


def test_save_and_list_all(engine):
	f1 = _make_finding(title="A")
	f2 = _make_finding(title="B")
	assert save_many(engine, [f1, f2]) == 2

	retrieved = list_all(engine)
	assert len(retrieved) == 2
	assert {f.title for f in retrieved} == {"A", "B"}


def test_list_by_target_filters(engine):
	save_many(
		engine,
		[
			_make_finding(target="127.0.0.1"),
			_make_finding(target="127.0.0.1"),
			_make_finding(target="example.local"),
		],
	)
	assert len(list_by_target(engine, "127.0.0.1")) == 2
	assert len(list_by_target(engine, "example.local")) == 1
	assert list_by_target(engine, "nope.local") == []


def test_list_by_severity_filters(engine):
	save_many(
		engine,
		[
			_make_finding(severity="high"),
			_make_finding(severity="high"),
			_make_finding(severity="low"),
			_make_finding(severity="info"),
		],
	)
	assert len(list_by_severity(engine, "high")) == 2
	assert len(list_by_severity(engine, "low")) == 1
	assert len(list_by_severity(engine, "info")) == 1
	assert list_by_severity(engine, "critical") == []


def test_roundtrip_preserves_all_fields(engine):
	"""El roundtrip DB → Finding mantiene datos complejos (listas/dicts)."""
	original = _make_finding(
		severity="high",
		cvss=7.5,
		evidence="Banner: Apache/2.4.25",
		owasp_ref=["A05:2021", "A06:2021"],
		remediation="Actualizar a Apache 2.4.62+",
		raw_output={"port": 80, "proto": "tcp", "nested": {"k": "v"}},
	)
	save_many(engine, [original])
	retrieved = list_all(engine)[0]

	assert retrieved.id == original.id
	assert retrieved.severity == "high"
	assert retrieved.cvss == 7.5
	assert retrieved.evidence == "Banner: Apache/2.4.25"
	assert retrieved.owasp_ref == ["A05:2021", "A06:2021"]
	assert retrieved.remediation == "Actualizar a Apache 2.4.62+"
	assert retrieved.raw_output == {"port": 80, "proto": "tcp", "nested": {"k": "v"}}


def test_clear_empties_table(engine):
	save_many(engine, [_make_finding(), _make_finding(), _make_finding()])
	assert len(list_all(engine)) == 3

	removed = clear(engine)
	assert removed == 3
	assert list_all(engine) == []


def test_clear_on_empty_is_safe(engine):
	"""clear() sobre tabla vacía no debe lanzar y debe devolver 0."""
	assert clear(engine) == 0


def test_list_all_ordering_is_newest_first(engine):
	"""Los findings más recientes aparecen primero."""
	from datetime import datetime, timedelta, timezone

	now = datetime.now(timezone.utc)
	old = _make_finding(title="old")
	old.timestamp = now - timedelta(minutes=10)
	new = _make_finding(title="new")
	new.timestamp = now

	save_many(engine, [old, new])
	retrieved = list_all(engine)
	assert retrieved[0].title == "new"
	assert retrieved[1].title == "old"
