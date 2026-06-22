"""Smoke tests de los 5 agents de Fase 2 y del orquestador HandoffBuilder.

NO invocan al LLM — sólo verifican:
- Cada factoría devuelve un `Agent` con nombre y tools correctas.
- Todos los agents tienen el flag `require_per_service_call_history_persistence`,
  que HandoffBuilder exige en `build()`.
- `build_pentest_workflow()` construye un Workflow sin explotar — es el
  smoke test clave de que la topología está bien cableada.
- La termination condition se comporta como se espera en casos típicos.

Ejecución:
	pytest tests/test_fase2_agents.py -v
"""

from __future__ import annotations

import pytest
from agent_framework import Agent, Message, Workflow

from nexus.agents.creds import build_creds_agent
from nexus.agents.network import build_network_agent
from nexus.agents.pentest import (
	_REPORTER_NAME,
	_build_termination_condition,
	build_pentest_workflow,
)
from nexus.agents.reporter import build_report_agent
from nexus.agents.triage import build_triage_agent
from nexus.agents.web import build_web_agent


# =============================================================================
# Factorías individuales
# =============================================================================


@pytest.mark.parametrize(
	"factory,expected_name",
	[
		(build_triage_agent, "TriageAgent"),
		(build_web_agent, "WebAgent"),
		(build_creds_agent, "CredsAgent"),
		(build_network_agent, "NetworkAgent"),
		(build_report_agent, _REPORTER_NAME),
	],
)
def test_agent_factory_returns_named_agent(factory, expected_name):
	"""Cada factoría devuelve un Agent con el nombre esperado y el flag
	de history persistence que HandoffBuilder exige."""
	agent = factory()
	assert isinstance(agent, Agent)
	assert agent.name == expected_name
	# HandoffBuilder.build() exige este flag en todos los participantes; si
	# alguien lo toca por descuido, este test salta antes de llegar a
	# build_pentest_workflow().
	assert agent.require_per_service_call_history_persistence is True


def _agent_tools(agent: Agent) -> list:
	"""Acceso a las tools de un Agent. AF las guarda en default_options,
	no como atributo directo — envolvemos el acceso para que los tests
	sigan legibles."""
	return list(agent.default_options.get("tools") or [])


@pytest.mark.parametrize(
	"factory,min_tools",
	[
		(build_triage_agent, 4),  # nmap + http_probe + dir_brute + findings_query
		(build_web_agent, 4),     # http_probe + dir_brute + sqli_probe + findings_query
		(build_creds_agent, 1),   # findings_query (tools propias aún no existen)
		(build_network_agent, 2), # nmap + findings_query
		(build_report_agent, 1),  # findings_query (reports aún no existen)
	],
)
def test_agent_has_expected_tool_count(factory, min_tools):
	"""Cada agent carga al menos las tools que debería tener en G.1+C."""
	agent = factory()
	assert len(_agent_tools(agent)) >= min_tools


def test_web_agent_incluye_sqli_probe():
	"""Post Milestone C: el WebAgent debe llevar sqli_probe."""
	agent = build_web_agent()
	tool_names = {getattr(t, "name", None) for t in _agent_tools(agent)}
	assert "sqli_probe" in tool_names, (
		f"WebAgent debería incluir sqli_probe, tools={tool_names}"
	)


def test_all_agents_include_findings_query():
	"""findings_query es la tool meta compartida — todos los agents la llevan."""
	factories = [
		build_triage_agent,
		build_web_agent,
		build_creds_agent,
		build_network_agent,
		build_report_agent,
	]
	for factory in factories:
		agent = factory()
		tool_names = {getattr(t, "name", None) for t in _agent_tools(agent)}
		assert "findings_query" in tool_names, (
			f"{agent.name} no incluye findings_query en tools={tool_names}"
		)


# =============================================================================
# Workflow HandoffBuilder
# =============================================================================


def test_build_pentest_workflow_returns_workflow():
	"""Smoke test clave: el HandoffBuilder acepta la topología completa."""
	workflow = build_pentest_workflow()
	assert isinstance(workflow, Workflow)


def test_build_pentest_workflow_accepts_custom_model():
	"""Pasar `model=...` no debe explotar (se propaga a las 5 factorías)."""
	workflow = build_pentest_workflow(model="fake-model:latest")
	assert isinstance(workflow, Workflow)


# =============================================================================
# Termination condition
# =============================================================================


def test_termination_condition_empty_conversation_no_termina():
	cond = _build_termination_condition()
	assert cond([]) is False


def test_termination_condition_mensaje_de_triage_no_termina():
	cond = _build_termination_condition()
	conv = [Message("assistant", ["intermedio"], author_name="TriageAgent")]
	assert cond(conv) is False


def test_termination_condition_ultimo_mensaje_de_reporter_termina():
	cond = _build_termination_condition()
	conv = [
		Message("assistant", ["recon done"], author_name="TriageAgent"),
		Message("assistant", ["web done"], author_name="WebAgent"),
		Message("assistant", ["final report"], author_name=_REPORTER_NAME),
	]
	assert cond(conv) is True


def test_termination_condition_reporter_en_medio_no_termina():
	"""Solo termina cuando el REPORTER es el ÚLTIMO. Si habló antes pero
	luego retomó otro agent (caso raro pero defensivo), no terminamos."""
	cond = _build_termination_condition()
	conv = [
		Message("assistant", ["report intermedio"], author_name=_REPORTER_NAME),
		Message("assistant", ["nuevo hallazgo"], author_name="TriageAgent"),
	]
	assert cond(conv) is False


def test_termination_condition_respeta_parametro_name():
	"""La fábrica acepta un nombre distinto — útil para refactors."""
	cond = _build_termination_condition(reporter_name="Custom")
	conv_custom = [Message("assistant", ["fin"], author_name="Custom")]
	conv_default = [Message("assistant", ["fin"], author_name=_REPORTER_NAME)]
	assert cond(conv_custom) is True
	assert cond(conv_default) is False
