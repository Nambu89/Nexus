"""Tests de `findings_query` — tool meta que comparten todos los agents.

Estrategia:
- `list_findings` (repo) se testea con engine in-memory directo.
- El wrapper `findings_query` (la @tool) se testea parchando
  `nexus.tools.meta.findings_query.make_engine` para que devuelva el engine
  in-memory del test. Así evitamos:
	1. Tocar `findings.db` real en disco.
	2. Depender de CONFIG.db_path.
	3. Crashes si el path default no tiene permisos en CI.
"""

from __future__ import annotations

import json

import pytest

import importlib

from nexus.models.finding import Finding
from nexus.storage import list_findings, make_engine, save_many
from nexus.tools.meta.findings_query import findings_query

# Importamos el MÓDULO explícitamente con importlib. No podemos usar
# `import nexus.tools.meta.findings_query as fq_tool_module` porque el
# `__init__.py` de `nexus.tools.meta` re-exporta el símbolo `findings_query`
# (el FunctionTool decorado), que ensombrece el atributo del submódulo en
# el paquete. `importlib.import_module` siempre devuelve el módulo real.
fq_tool_module = importlib.import_module("nexus.tools.meta.findings_query")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def engine():
	"""Engine in-memory limpio por test."""
	return make_engine(":memory:")


@pytest.fixture
def patched_engine(engine, monkeypatch):
	"""Parchea `make_engine` dentro de findings_query para que use el in-memory.

	`@tool` envuelve la función, pero el decorador no intercepta el call
	interno a make_engine — con que el símbolo que findings_query resuelve
	apunte a una factoría que devuelva nuestro engine es suficiente.
	"""
	monkeypatch.setattr(fq_tool_module, "make_engine", lambda: engine)
	return engine


def _mk(**overrides) -> Finding:
	defaults = {
		"tool": "nmap",
		"category": "network",
		"severity": "info",
		"title": "dummy",
		"description": "dummy",
		"target": "127.0.0.1",
	}
	defaults.update(overrides)
	return Finding(**defaults)


# ---------------------------------------------------------------------------
# list_findings (repo directo)
# ---------------------------------------------------------------------------


def test_list_findings_empty_db(engine):
	assert list_findings(engine) == []


def test_list_findings_sin_filtros_devuelve_todo_desc(engine):
	save_many(
		engine,
		[
			_mk(title="A"),
			_mk(title="B"),
			_mk(title="C"),
		],
	)
	rows = list_findings(engine)
	assert len(rows) == 3
	# orden desc por timestamp — como se insertan en el mismo instante los
	# 3 comparten tz-aware timestamp, no forzamos orden estricto aquí.
	assert {r.title for r in rows} == {"A", "B", "C"}


def test_list_findings_filtro_target(engine):
	save_many(
		engine,
		[
			_mk(target="http://127.0.0.1:3000"),
			_mk(target="http://127.0.0.1:3000"),
			_mk(target="http://127.0.0.1:8081"),
		],
	)
	rows = list_findings(engine, target="http://127.0.0.1:3000")
	assert len(rows) == 2
	assert all(r.target == "http://127.0.0.1:3000" for r in rows)


def test_list_findings_filtro_severity(engine):
	save_many(
		engine,
		[
			_mk(severity="high", title="h1"),
			_mk(severity="high", title="h2"),
			_mk(severity="low", title="l1"),
		],
	)
	rows = list_findings(engine, severity="high")
	assert len(rows) == 2
	assert all(r.severity == "high" for r in rows)


def test_list_findings_filtro_tool(engine):
	save_many(
		engine,
		[
			_mk(tool="nmap"),
			_mk(tool="http_probe"),
			_mk(tool="http_probe"),
		],
	)
	rows = list_findings(engine, tool="http_probe")
	assert len(rows) == 2
	assert all(r.tool == "http_probe" for r in rows)


def test_list_findings_filtros_combinados(engine):
	save_many(
		engine,
		[
			_mk(tool="nmap", severity="high", target="h1"),
			_mk(tool="nmap", severity="low", target="h1"),
			_mk(tool="http_probe", severity="high", target="h1"),
			_mk(tool="nmap", severity="high", target="h2"),
		],
	)
	rows = list_findings(
		engine, tool="nmap", severity="high", target="h1"
	)
	assert len(rows) == 1
	assert rows[0].tool == "nmap"
	assert rows[0].severity == "high"
	assert rows[0].target == "h1"


def test_list_findings_respecta_limit(engine):
	save_many(engine, [_mk(title=f"t{i}") for i in range(10)])
	assert len(list_findings(engine, limit=3)) == 3
	assert len(list_findings(engine, limit=100)) == 10  # hay 10, devuelve 10


def test_list_findings_clampa_limit_a_rango_sano(engine):
	# limit=0 → debería comportarse como 1 (clamp inferior)
	save_many(engine, [_mk(title=f"t{i}") for i in range(3)])
	assert len(list_findings(engine, limit=0)) == 1
	# limit enorme → clampa a 500, pero al haber solo 3 devuelve 3
	assert len(list_findings(engine, limit=10_000)) == 3


# ---------------------------------------------------------------------------
# findings_query (la @tool que verá el LLM)
# ---------------------------------------------------------------------------


def _invoke_tool(tool_obj, **kwargs) -> str:
	"""Invoca una tool de agent_framework desde un test.

	`@tool` envuelve la función en un AIFunction. Para llamar a la lógica
	subyacente sin pasar por el dispatcher de Agent Framework, usamos la
	función original expuesta en el atributo interno. Si el helper no está
	disponible, caemos al __wrapped__ (convención de functools).
	"""
	inner = getattr(tool_obj, "func", None) or getattr(tool_obj, "__wrapped__", None)
	if inner is None:
		# como último recurso, invocamos tool_obj directo — algunos wrappers
		# de AF son callables
		return tool_obj(**kwargs)
	return inner(**kwargs)


def test_findings_query_db_vacia_devuelve_count_0(patched_engine):
	out = _invoke_tool(findings_query)
	payload = json.loads(out)
	assert payload["count"] == 0
	assert payload["findings"] == []
	assert "filters" in payload


def test_findings_query_devuelve_findings_persistidos(patched_engine):
	save_many(
		patched_engine,
		[_mk(title="pepe", severity="high", target="http://127.0.0.1:3000")],
	)
	out = _invoke_tool(findings_query)
	payload = json.loads(out)
	assert payload["count"] == 1
	assert payload["findings"][0]["title"] == "pepe"
	assert payload["findings"][0]["severity"] == "high"


def test_findings_query_filtra_por_severidad(patched_engine):
	save_many(
		patched_engine,
		[
			_mk(severity="high", title="h"),
			_mk(severity="low", title="l"),
			_mk(severity="info", title="i"),
		],
	)
	out = _invoke_tool(findings_query, severity="high")
	payload = json.loads(out)
	assert payload["count"] == 1
	assert payload["findings"][0]["title"] == "h"
	assert payload["filters"]["severity"] == "high"


def test_findings_query_filtra_por_tool_name(patched_engine):
	save_many(
		patched_engine,
		[
			_mk(tool="nmap"),
			_mk(tool="dir_brute"),
			_mk(tool="dir_brute"),
		],
	)
	out = _invoke_tool(findings_query, tool_name="dir_brute")
	payload = json.loads(out)
	assert payload["count"] == 2
	assert all(f["tool"] == "dir_brute" for f in payload["findings"])


def test_findings_query_maneja_db_rota_sin_crashear(monkeypatch):
	"""Si make_engine falla, devolvemos error en el JSON — nunca propagamos
	la excepción al LLM (le haríamos reventar el tool-call).
	"""
	def _boom():
		raise RuntimeError("disk full")

	monkeypatch.setattr(fq_tool_module, "make_engine", _boom)

	out = _invoke_tool(findings_query)
	payload = json.loads(out)
	assert payload["count"] == 0
	assert payload["findings"] == []
	assert "error" in payload
	assert "disk full" in payload["error"]
