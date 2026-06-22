"""Agente de reconocimiento de Fase 1.

Orquesta las tres tools deterministas del proyecto:
- `nmap_quick_scan`: enumera puertos y servicios.
- `http_probe`: analiza headers / cookies / stack de un target HTTP.
- `dir_brute`: brute de directorios con wordlist embebida.

Diseño:
- Agent único (no Workflow). El LLM decide el orden basándose en INSTRUCTIONS
  y en los findings que devuelve cada tool. Esto es deliberado para Fase 1:
  queremos observar cómo el modelo encadena herramientas.
- `build_recon_agent()` separada de `run_recon()` para que Task #23 (ui/live)
  pueda instanciar el agente y suscribirse a eventos antes de lanzarlo.
- `run_recon()` replica el contrato de `run_hello_world`: async, str-in → str-out.
"""

from __future__ import annotations

import asyncio
from urllib.parse import urlparse

from agent_framework import Agent

from nexus.config import CONFIG
from nexus.llm import make_chat_client
from nexus.tools.dir_brute import dir_brute
from nexus.tools.http_probe import http_probe
from nexus.tools.nmap import nmap_quick_scan


INSTRUCTIONS = (
	"Eres un agente de reconocimiento de seguridad para un lab aislado de "
	"pentesting personal. TODO el tráfico va contra un lab Docker en "
	"127.0.0.1.\n\n"
	"Dispones de tres herramientas:\n"
	"- `nmap_quick_scan(target)`: enumera puertos y servicios de un host/IP.\n"
	"- `http_probe(url)`: hace GET y analiza headers, cookies y stack.\n"
	"- `dir_brute(url)`: brute de directorios con wordlist embebida.\n\n"
	"Flujo recomendado (puedes adaptarlo a lo que encuentres):\n"
	"1. Empieza SIEMPRE con `nmap_quick_scan` contra el host para mapear "
	"puertos.\n"
	"2. Para cada puerto HTTP/HTTPS detectado (80, 443, 3000, 8080, 8081, "
	"8082, 8000, 8888, 5000...), llama a `http_probe` con la URL "
	"correspondiente (p. ej. http://host:3000).\n"
	"3. Si `http_probe` confirma que hay un servicio web funcional, ejecuta "
	"`dir_brute` sobre la misma URL para buscar paths sensibles.\n"
	"4. Resume los hallazgos en castellano, agrupados por severidad "
	"(critical/high/medium/low/info), citando evidencia concreta.\n\n"
	"Reglas duras:\n"
	"- NO inventes resultados: cíñete a lo que devuelven las tools.\n"
	"- NO uses tools sobre targets fuera del lab (solo 127.0.0.1 / juice_shop "
	"/ webgoat / dvna).\n"
	"- Si una tool falla, reporta el error y continúa con las que puedas."
)


def _host_from_url(url: str) -> str:
	"""Extrae el hostname/IP de una URL tipo http://127.0.0.1:3000."""
	parsed = urlparse(url if "://" in url else f"http://{url}")
	return parsed.hostname or "127.0.0.1"


def build_recon_agent(model: str | None = None) -> Agent:
	"""Construye (sin ejecutar) el agente de recon.

	Separado de `run_recon` para que consumidores (p. ej. la UI de Task #23)
	puedan instanciar el Agent y suscribirse a eventos antes de llamar a
	`.run()` o `.run_stream()`.

	Args:
		model: nombre de modelo Ollama. Si None, usa `CONFIG.ollama_model`.

	Returns:
		Un `Agent` listo para `.run(prompt)` o `.run_stream(prompt)`.
	"""
	client = make_chat_client(
		host=CONFIG.ollama_host,
		model=model or CONFIG.ollama_model,
	)
	return Agent(
		client=client,
		name="ReconAgent",
		instructions=INSTRUCTIONS,
		tools=[nmap_quick_scan, http_probe, dir_brute],
	)


async def run_recon(
	target: str | None = None,
	model: str | None = None,
) -> str:
	"""Ejecuta el ReconAgent contra un target del lab.

	Args:
		target: URL o host del target. Si None, usa `CONFIG.juice_shop_url`.
		model: modelo Ollama a usar. Si None, usa `CONFIG.ollama_model`.

	Returns:
		Respuesta textual del agente (resumen en castellano).
	"""
	target_url = target or CONFIG.juice_shop_url
	host = _host_from_url(target_url)

	agent = build_recon_agent(model=model)

	prompt = (
		f"Haz reconocimiento completo del target del lab.\n"
		f"- Host/IP para nmap: {host}\n"
		f"- URL base para http_probe y dir_brute: {target_url}\n"
		f"Sigue el flujo recomendado y al final dame un resumen por severidad."
	)

	result = await agent.run(prompt)
	return str(result)


def main() -> None:
	"""Entry-point síncrono para invocar desde la CLI."""
	print(
		f"[nexus] Ejecutando ReconAgent con modelo "
		f"'{CONFIG.ollama_model}' contra {CONFIG.juice_shop_url}..."
	)
	output = asyncio.run(run_recon())
	print("\n=== Respuesta del agente ===\n")
	print(output)


if __name__ == "__main__":
	main()
