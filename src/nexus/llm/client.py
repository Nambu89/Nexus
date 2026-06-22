"""Factory de chat client de Nexus.

Centraliza la construcción del `OllamaChatClient` para que TODOS los agents
usen exactamente la misma configuración — incluido el middleware que
compensa incompatibilidades del conector (ver `nexus.llm.middleware`).

Por qué una factory y no instanciación directa en cada agent:
	- DRY: 7 agents (triage, web, creds, network, reporter, recon,
	  hello_world) construyen el mismo cliente. Si mañana añadimos un
	  segundo middleware (telemetría, rate-limit) o cambiamos de backend,
	  se toca un único sitio.
	- DIP: los agents dependen de `make_chat_client`, no de
	  `OllamaChatClient` directamente.
	- Testable: el test de la factory verifica que el middleware queda
	  enganchado, así cualquier regresión salta al instante.

No usamos una subclase de `OllamaChatClient` porque dependería de métodos
privados del conector (`_prepare_options`). El middleware es API pública
y no se rompe si Microsoft refactoriza internals.
"""

from __future__ import annotations

from agent_framework.ollama import OllamaChatClient

from nexus.llm.middleware import StripUnsupportedOllamaOptions


def make_chat_client(
	*,
	model: str,
	host: str | None = None,
) -> OllamaChatClient:
	"""Construye un `OllamaChatClient` con la configuración de Nexus.

	Args:
		model: nombre del modelo Ollama (p.ej. "qwen3:8b").
		host: URL base del servidor Ollama. Si None, el conector usa el
			default (`http://localhost:11434` o `$OLLAMA_HOST`).

	Returns:
		Una instancia de `OllamaChatClient` con el middleware
		`StripUnsupportedOllamaOptions` registrado. Sustituye 1-a-1 la
		llamada `OllamaChatClient(host=..., model=...)` que los agents
		hacían directamente.

	Notas:
		- Creamos una instancia NUEVA del middleware por cliente. Es
		  `stateless` (sólo lee un `ClassVar`) así que compartir instancia
		  no rompería nada, pero preferimos no acoplar vidas.
		- Si añadimos más middleware en el futuro (telemetría, logging)
		  este es el único sitio a tocar.
	"""
	return OllamaChatClient(
		host=host,
		model=model,
		middleware=[StripUnsupportedOllamaOptions()],
	)
