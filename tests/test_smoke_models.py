"""Smoke test de tool-calling con ambos modelos Ollama.

Usa una tool "trivial" (no nmap, para descartar fallos de nmap.exe en PATH)
y comprueba si cada modelo la invoca correctamente. Sirve como red de
seguridad para el criterio de éxito de Fase 0.

Ejecución:
	pytest tests/test_smoke_models.py -v

Requiere que Ollama esté corriendo y que ambos modelos estén pulled:
	ollama pull dolphin-llama3:8b
	ollama pull qwen3:8b
"""

from __future__ import annotations

import pytest
from agent_framework import Agent, tool
from agent_framework.ollama import OllamaChatClient

from nexus.config import CONFIG


# Flag mutable para detectar que la tool ha sido invocada por el modelo.
_CALLS: dict[str, int] = {"count": 0}


@tool(approval_mode="never_require")
def magic_number() -> str:
	"""Devuelve el número mágico que el asistente necesita."""
	_CALLS["count"] += 1
	return "El número mágico es 42."


async def _ask_model(model: str) -> tuple[str, int]:
	"""Crea un agente con el modelo dado y le pide el número mágico.

	Returns:
		(respuesta_texto, n_invocaciones_tool)
	"""
	_CALLS["count"] = 0
	client = OllamaChatClient(host=CONFIG.ollama_host, model=model)
	agent = Agent(
		client=client,
		name="SmokeAgent",
		instructions=(
			"Eres un asistente de prueba. Cuando te pregunten por el número "
			"mágico, usa obligatoriamente la herramienta `magic_number` "
			"para obtenerlo. No inventes el valor."
		),
		tools=magic_number,
	)
	result = await agent.run("¿Cuál es el número mágico? Usa la tool.")
	return str(result), _CALLS["count"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
	"model",
	[CONFIG.ollama_model, CONFIG.ollama_model_fallback],
	ids=["primary", "fallback"],
)
async def test_tool_calling(model: str) -> None:
	"""Cada modelo debería invocar la tool al menos una vez."""
	text, calls = await _ask_model(model)
	assert calls >= 1, (
		f"El modelo '{model}' no invocó la tool `magic_number`. "
		f"Respuesta: {text!r}"
	)
	assert "42" in text, (
		f"El modelo '{model}' invocó la tool pero no propagó el valor '42' "
		f"a la respuesta. Respuesta: {text!r}"
	)
