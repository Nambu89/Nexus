"""WebAgent — especialista en explotación de aplicaciones web.

Fase 2 / Milestone C en progreso:
- sqli_probe → disponible (C.1-C.5).
- xss_probe, jwt_inspector, secret_finder → pendientes.
- Tools Fase 1 (`http_probe`, `dir_brute`) siguen disponibles para recon
  web profundo.
- `findings_query` para leer contexto compartido.

Conforme cada tool nueva aterrice, se añade aquí en `tools=[...]` y se
actualiza la sección correspondiente de INSTRUCTIONS.
"""

from __future__ import annotations

from agent_framework import Agent

from nexus.config import CONFIG
from nexus.llm import make_chat_client
from nexus.tools.command_injection import command_injection
from nexus.tools.dir_brute import dir_brute
from nexus.tools.http_probe import http_probe
from nexus.tools.meta import findings_query
from nexus.tools.sqli_probe import sqli_probe
from nexus.tools.xss_probe import xss_probe


INSTRUCTIONS = (
	"Eres el especialista en explotación web de Nexus. Te pasan el "
	"control cuando el TriageAgent ha confirmado HTTP/HTTPS vivo.\n\n"
	"Tu trabajo:\n"
	"1. Consulta con `findings_query` lo que ya se ha descubierto "
	"(endpoints, headers, paths encontrados por dir_brute).\n"
	"2. Profundiza sobre los endpoints interesantes con `http_probe` "
	"y `dir_brute` en rutas específicas si hace falta.\n"
	"3. Usa `sqli_probe` contra endpoints que acepten input de usuario "
	"(login, búsqueda, filtros, IDs en query). Pasa la URL con el query "
	"string original y/o el body JSON — la tool fuzzea automáticamente "
	"cada parámetro string. USO SÓLO EN LAB AISLADO.\n"
	"4. Usa `xss_probe` para XSS reflejado (mismo fuzz por parámetro). Si "
	"sospechas inyección de comandos, usa `command_injection` — REQUIERE "
	"APROBACIÓN HUMANA (HITL) por ser acción intrusiva (EXPLOIT).\n"
	"5. Haz handoff cuando agotes caminos:\n"
	"   - `CredsAgent`: si has encontrado un panel de login.\n"
	"   - `TriageAgent`: si necesitas un re-recon diferente.\n"
	"   - `ReportAgent`: si no hay más que hacer.\n\n"
	"Reglas duras:\n"
	"- Usa SIEMPRE `findings_query` al empezar, no re-escanees lo que ya "
	"está en la DB.\n"
	"- Todo el tráfico va al lab local (127.0.0.1 y aliases de Docker).\n"
	"- Reporta findings concretos con evidencia, no inventes payloads "
	"que no hayas ejecutado."
)


def build_web_agent(model: str | None = None) -> Agent:
	"""Construye el WebAgent listo para HandoffBuilder."""
	client = make_chat_client(
		host=CONFIG.ollama_host,
		model=model or CONFIG.ollama_model,
	)
	return Agent(
		client=client,
		name="WebAgent",
		description=(
			"Especialista web: SQLi, XSS, JWT, secrets, endpoints "
			"sensibles. Recibe control tras detectar HTTP/HTTPS."
		),
		instructions=INSTRUCTIONS,
		tools=[http_probe, dir_brute, sqli_probe, xss_probe, command_injection, findings_query],
		require_per_service_call_history_persistence=True,
	)
