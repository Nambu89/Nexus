"""Smoke tests de `nexus.agents.recon`.

No invoca al LLM — eso es responsabilidad de Task #26 (verificación e2e).
Sólo verificamos:
- El módulo importa.
- `_host_from_url` parsea URLs / hosts plano correctamente.
- `build_recon_agent()` devuelve un `Agent` sin petar.

Ejecución:
	pytest tests/test_recon_agent.py -v
"""

from __future__ import annotations

import pytest

from nexus.agents import recon


# =============================================================================
# Helpers
# =============================================================================

@pytest.mark.parametrize(
	"url,expected",
	[
		("http://127.0.0.1:3000", "127.0.0.1"),
		("https://localhost/x/y", "localhost"),
		("http://webgoat:8080", "webgoat"),
		("127.0.0.1", "127.0.0.1"),
		("juice-shop:3000", "juice-shop"),
	],
)
def test_host_from_url(url: str, expected: str) -> None:
	assert recon._host_from_url(url) == expected


# =============================================================================
# Construcción del agente
# =============================================================================

def test_build_recon_agent_returns_agent() -> None:
	"""`build_recon_agent()` debe devolver un Agent sin contactar al LLM."""
	from agent_framework import Agent

	agent = recon.build_recon_agent()
	assert isinstance(agent, Agent)
	assert agent.name == "ReconAgent"


def test_build_recon_agent_accepts_custom_model() -> None:
	agent = recon.build_recon_agent(model="fake-model:latest")
	# No podemos inspeccionar fácilmente el client sin tocar internals,
	# pero el hecho de que no pete al construir ya es señal.
	assert agent is not None


def test_instructions_mention_the_three_tools() -> None:
	"""El prompt debe referirse explícitamente a las tres tools."""
	instr = recon.INSTRUCTIONS
	assert "nmap_quick_scan" in instr
	assert "http_probe" in instr
	assert "dir_brute" in instr


def test_instructions_include_lab_guardrail() -> None:
	"""Debe recordar al modelo que SÓLO se usa en el lab."""
	assert "127.0.0.1" in recon.INSTRUCTIONS
	assert "NO inventes" in recon.INSTRUCTIONS
