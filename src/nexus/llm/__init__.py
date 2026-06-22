"""Paquete `nexus.llm`: construcción y configuración del chat client.

Expone la API pública que los agents de Nexus deben usar para instanciar su
cliente de LLM. Oculta el conector concreto (Ollama) y los middlewares de
compatibilidad.

Uso típico desde un agent:

	from nexus.llm import make_chat_client

	client = make_chat_client(model="qwen3:8b", host="http://localhost:11434")
"""

from __future__ import annotations

from nexus.llm.client import make_chat_client
from nexus.llm.middleware import StripUnsupportedOllamaOptions

__all__ = [
	"StripUnsupportedOllamaOptions",
	"make_chat_client",
]
