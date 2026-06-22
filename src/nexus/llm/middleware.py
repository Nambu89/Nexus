"""Middleware de ChatClient para Nexus.

Este módulo existe principalmente para un workaround concreto: el conector
`agent_framework_ollama==1.0.0b260421` declara `allow_multiple_tool_calls`
como opción "no soportada" en su `OllamaChatOptions` TypedDict, pero se
olvida de excluirla en `_prepare_options`. Cuando `HandoffBuilder` fuerza
`allow_multiple_tool_calls = False` en cada agente clonado, la clave termina
como kwarg suelto en `ollama.AsyncClient.chat(**options_dict)` y revienta
con TypeError porque el paquete `ollama>=0.5.x` ya no acepta **kwargs
extra.

La solución limpia: un `ChatMiddleware` que se registra en el `OllamaChatClient`
y filtra las keys declaradas como incompatibles ANTES de que lleguen al
handler final del pipeline (donde se reconstruye la llamada al client). Es
la API pública de Agent Framework — no dependemos de métodos privados.

Extender: si aparecen más keys incompatibles en el futuro, añadir a
`StripUnsupportedOllamaOptions.UNSUPPORTED_KEYS` y listo. No hay que tocar
los agents ni la factory.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, ClassVar

from agent_framework import ChatContext, ChatMiddleware


class StripUnsupportedOllamaOptions(ChatMiddleware):
	"""Elimina del `ChatOptions` las claves que el conector Ollama declara
	como "no soportadas" pero pasa por error al cliente subyacente.

	Motivación concreta:
		`agent_framework_ollama._chat_client.OllamaChatOptions` marca
		`allow_multiple_tool_calls: None` (= "not configurable") pero el
		método `_prepare_options()` sólo excluye `{"instructions",
		"tool_choice"}` del paso de ensamblado, así que cualquier valor
		no-None de esta key se cuela como kwarg top-level en la llamada
		a `ollama.AsyncClient.chat()`.

		`HandoffBuilder` fuerza `allow_multiple_tool_calls = False` en
		cada agente clonado (ver `agent_framework_orchestrations/
		_handoff.py:278`), así que el bug se dispara en TODOS los
		workflows de handoff.

	Diseño:
		- El set de keys a filtrar es un `ClassVar[frozenset]` para poder
		  extenderlo en subclases sin estado de instancia.
		- Sólo reasignamos `context.options` si realmente había algo que
		  filtrar — micro-optimización honesta y evita crear dicts nuevos
		  innecesarios.
		- Si `context.options is None`, no hacemos nada (no hay keys).

	Cumplimiento SOLID:
		- SRP: única responsabilidad → filtrar keys incompatibles.
		- OCP: extender = modificar `UNSUPPORTED_KEYS` en una subclase o
		  añadir keys a la constante; los consumidores no cambian.
		- DIP: depende de la abstracción pública `ChatMiddleware`, no de
		  internals del conector Ollama.
	"""

	#: Keys que el conector de Ollama no soporta pero que pueden colarse
	#: en las opciones del request. Si aparecen más en el futuro, se
	#: añaden aquí.
	UNSUPPORTED_KEYS: ClassVar[frozenset[str]] = frozenset(
		{
			"allow_multiple_tool_calls",
		}
	)

	async def process(
		self,
		context: ChatContext,
		call_next: Callable[[], Awaitable[None]],
	) -> None:
		"""Filtra las keys incompatibles de `context.options` y delega.

		Args:
			context: ChatContext del pipeline. Mutamos `options` si
				aplica, luego llamamos a `call_next()` para que el
				handler final reciba la versión ya limpia.
			call_next: siguiente eslabón del pipeline.
		"""
		options = context.options
		if options is not None:
			# Sólo reasignamos si alguna key prohibida está presente.
			# No hace falta iterar todo el dict para saberlo.
			overlap = self.UNSUPPORTED_KEYS.intersection(options.keys())
			if overlap:
				filtered: dict[str, Any] = {
					k: v for k, v in options.items() if k not in overlap
				}
				context.options = filtered

		await call_next()
