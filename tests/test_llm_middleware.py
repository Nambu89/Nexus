"""Tests de `nexus.llm.middleware` (Milestone H.6).

Unit tests del `StripUnsupportedOllamaOptions` sin tocar Ollama ni la red.
Construimos un `ChatContext` fake, lo pasamos al middleware y verificamos
que:

- Filtra la key `allow_multiple_tool_calls` cuando está presente.
- Preserva el resto de keys intactas.
- No pete si `context.options is None`.
- `call_next()` se llama SIEMPRE (incluso si no hay nada que filtrar).

No comprobamos que el conector real de Ollama reciba el dict limpio
(eso es integración, queda para el smoke test E2E). Aquí aislamos la
unidad: la lógica de filtrado.

Ejecución:
	pytest tests/test_llm_middleware.py -v
"""

from __future__ import annotations

from typing import Any

import pytest
from agent_framework import ChatContext

from nexus.llm.middleware import StripUnsupportedOllamaOptions


# =============================================================================
# Helpers
# =============================================================================


def _make_context(options: dict[str, Any] | None) -> ChatContext:
	"""Construye un ChatContext mínimo para testear el middleware.

	Pasamos `client=None` por type-hint laxo; el middleware no lo toca.
	`messages=[]` es válido para este test porque el middleware tampoco
	los mira.
	"""
	return ChatContext(
		client=None,  # type: ignore[arg-type]
		messages=[],
		options=options,
		stream=False,
	)


class _CallTracker:
	"""Track que `call_next` fue invocado. Evita usar mocks pesados."""

	def __init__(self) -> None:
		self.called = False

	async def __call__(self) -> None:
		self.called = True


# =============================================================================
# Tests
# =============================================================================


@pytest.mark.asyncio
async def test_filtra_allow_multiple_tool_calls() -> None:
	ctx = _make_context(
		{
			"allow_multiple_tool_calls": False,
			"temperature": 0.7,
			"model": "qwen3:8b",
		}
	)
	tracker = _CallTracker()

	await StripUnsupportedOllamaOptions().process(ctx, tracker)

	assert ctx.options is not None
	assert "allow_multiple_tool_calls" not in ctx.options
	# El resto debe seguir tal cual.
	assert ctx.options["temperature"] == 0.7
	assert ctx.options["model"] == "qwen3:8b"
	assert tracker.called is True


@pytest.mark.asyncio
async def test_preserva_opciones_cuando_no_hay_keys_prohibidas() -> None:
	original = {
		"temperature": 0.3,
		"model": "qwen3:8b",
		"max_tokens": 1024,
	}
	ctx = _make_context(original.copy())
	tracker = _CallTracker()

	await StripUnsupportedOllamaOptions().process(ctx, tracker)

	# No había nada que filtrar → options debe mantener EXACTAMENTE las
	# mismas keys y valores.
	assert ctx.options == original
	assert tracker.called is True


@pytest.mark.asyncio
async def test_options_none_no_pete() -> None:
	ctx = _make_context(None)
	tracker = _CallTracker()

	await StripUnsupportedOllamaOptions().process(ctx, tracker)

	# options sigue siendo None y no petó.
	assert ctx.options is None
	assert tracker.called is True


@pytest.mark.asyncio
async def test_call_next_siempre_se_llama() -> None:
	# Verificamos los 3 escenarios (filtra / no filtra / None) en uno solo
	# por si se escapa algún return anticipado.
	for options in [
		{"allow_multiple_tool_calls": True},
		{"temperature": 0.5},
		None,
	]:
		ctx = _make_context(options if options is None else dict(options))
		tracker = _CallTracker()
		await StripUnsupportedOllamaOptions().process(ctx, tracker)
		assert tracker.called is True, f"call_next no se llamó para {options=}"


@pytest.mark.asyncio
async def test_extender_unsupported_keys_via_subclase() -> None:
	# Verifica que la constante es extensible sin modificar la clase base.
	class _Extended(StripUnsupportedOllamaOptions):
		UNSUPPORTED_KEYS = frozenset({"allow_multiple_tool_calls", "foo"})

	ctx = _make_context(
		{
			"allow_multiple_tool_calls": False,
			"foo": "bar",
			"temperature": 0.1,
		}
	)
	tracker = _CallTracker()

	await _Extended().process(ctx, tracker)

	assert ctx.options is not None
	assert "allow_multiple_tool_calls" not in ctx.options
	assert "foo" not in ctx.options
	assert ctx.options["temperature"] == 0.1
