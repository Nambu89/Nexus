"""Tests de `nexus.llm.client.make_chat_client` (Milestone H.6).

Verifica el contrato de la factory: el cliente devuelto contiene el
middleware `StripUnsupportedOllamaOptions` enganchado y propaga `model`
y `host` al `OllamaChatClient` subyacente.

No tocamos la red: `OllamaChatClient` se instancia sin llamar a Ollama
(lo que pasa al construir es sólo setup de URL base y carga de settings).

Ejecución:
	pytest tests/test_llm_client.py -v
"""

from __future__ import annotations

from agent_framework.ollama import OllamaChatClient

from nexus.llm import StripUnsupportedOllamaOptions, make_chat_client


def test_make_chat_client_devuelve_OllamaChatClient() -> None:
	client = make_chat_client(model="qwen3:8b", host="http://localhost:11434")
	assert isinstance(client, OllamaChatClient)


def test_make_chat_client_inyecta_strip_middleware() -> None:
	client = make_chat_client(model="qwen3:8b", host="http://localhost:11434")

	# El layer `ChatMiddlewareLayer` guarda la lista en `chat_middleware`
	# (atributo público). El OllamaChatClient también hace una copia en
	# `self.middleware` — ambos deben contener nuestro filtro.
	assert any(
		isinstance(m, StripUnsupportedOllamaOptions)
		for m in client.chat_middleware
	), "StripUnsupportedOllamaOptions no está en client.chat_middleware"


def test_make_chat_client_propaga_model() -> None:
	client = make_chat_client(model="qwen3:8b", host="http://localhost:11434")
	assert client.model == "qwen3:8b"


def test_make_chat_client_host_none_usa_default_del_conector() -> None:
	# Con host=None el conector decide (default http://localhost:11434 o
	# $OLLAMA_HOST). No asertamos la URL exacta — sólo que la construcción
	# no pete y que `client.host` queda seteado a algo.
	client = make_chat_client(model="qwen3:8b", host=None)
	assert client.host  # string no vacío
