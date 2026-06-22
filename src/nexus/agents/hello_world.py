"""Agente hello-world de Fase 0.

Demuestra que Agent Framework 1.0 + Ollama + el modelo elegido + una tool
de nmap funcionan end-to-end contra un target del lab aislado.

API verificada contra samples oficiales del repo microsoft/agent-framework
(abril 2026): patrón `Agent(client=make_chat_client(...), tools=[...])`,
donde `make_chat_client` encapsula el `OllamaChatClient` + middleware de
compatibilidad (ver `nexus.llm`).
"""

from __future__ import annotations

import asyncio
from urllib.parse import urlparse

from agent_framework import Agent

from nexus.config import CONFIG
from nexus.llm import make_chat_client
from nexus.tools.nmap import nmap_quick_scan


INSTRUCTIONS = (
	"Eres un agente de reconocimiento de seguridad para un lab aislado de "
	"pentesting personal. Cuando te den un target, usa la herramienta "
	"`nmap_quick_scan` para enumerar puertos y servicios. Luego resume los "
	"hallazgos en español de forma concisa, indicando riesgos evidentes si "
	"los hay. No inventes resultados: cíñete a lo devuelto por la tool."
)


def _host_from_url(url: str) -> str:
	"""Extrae el hostname/IP de una URL tipo http://127.0.0.1:3000."""
	parsed = urlparse(url if "://" in url else f"http://{url}")
	return parsed.hostname or "127.0.0.1"


async def run_hello_world(
	target: str | None = None,
	model: str | None = None,
) -> str:
	"""Crea un ReconAgent y lo ejecuta contra un target del lab.

	Args:
		target: URL o host del target. Si es None, usa Juice Shop del config.
		model: modelo Ollama a usar. Si es None, usa `CONFIG.ollama_model`.

	Returns:
		Respuesta textual del agente.
	"""
	target_url = target or CONFIG.juice_shop_url
	host = _host_from_url(target_url)

	client = make_chat_client(
		host=CONFIG.ollama_host,
		model=model or CONFIG.ollama_model,
	)

	agent = Agent(
		client=client,
		name="ReconAgent",
		instructions=INSTRUCTIONS,
		tools=nmap_quick_scan,
	)

	result = await agent.run(
		f"Haz reconocimiento del target {host} y resume qué encuentras."
	)
	return str(result)


def main() -> None:
	"""Entry-point síncrono para invocar desde la CLI."""
	print(
		f"[nexus] Ejecutando ReconAgent con modelo '{CONFIG.ollama_model}' "
		f"contra {CONFIG.juice_shop_url}..."
	)
	output = asyncio.run(run_hello_world())
	print("\n=== Respuesta del agente ===\n")
	print(output)


if __name__ == "__main__":
	main()
