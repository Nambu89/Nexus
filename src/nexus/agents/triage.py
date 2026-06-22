"""TriageAgent — agente de reconocimiento y routing de Fase 2.

Es el `start_agent` del workflow Handoff. Ejecuta un recon inicial (nmap +
http_probe + dir_brute, las 3 tools heredadas de Fase 1) y decide a qué
especialista pasar el control.

Diseño:
- Reutiliza literalmente las 3 tools de Fase 1 — no se reescriben.
- Añade `findings_query` para que el propio Triage pueda re-consultar el
  estado si el LLM se lía en una segunda vuelta tras volver de Web/Creds.
- `require_per_service_call_history_persistence=True` es **obligatorio**
  en cualquier Agent que participe en un workflow HandoffBuilder. Sin él,
  `HandoffBuilder.build()` lanza ValueError.
- La descripción corta (`description=`) la usa HandoffBuilder para generar
  la descripción por defecto del handoff tool; merece la pena ser explícito.
"""

from __future__ import annotations

from agent_framework import Agent

from nexus.config import CONFIG
from nexus.llm import make_chat_client
from nexus.tools.dir_brute import dir_brute
from nexus.tools.http_probe import http_probe
from nexus.tools.meta import findings_query
from nexus.tools.nmap import nmap_quick_scan


INSTRUCTIONS = (
	"Eres el agente de triaje de Nexus, un lab aislado de pentesting "
	"personal contra 127.0.0.1. TODO el tráfico va contra ese lab.\n\n"
	"Tu trabajo:\n"
	"1. Hacer reconocimiento inicial del target con `nmap_quick_scan` "
	"(host/IP) para mapear puertos.\n"
	"2. Para cada puerto HTTP/HTTPS detectado, llamar a `http_probe` con "
	"la URL correspondiente.\n"
	"3. Si http_probe confirma servicio web vivo, llamar a `dir_brute` "
	"para descubrir paths.\n"
	"4. Decidir el siguiente especialista y hacer handoff:\n"
	"   - `WebAgent`: si hay HTTP/HTTPS con contenido interesante "
	"(formularios, endpoints, login).\n"
	"   - `NetworkAgent`: si hay puertos no-web (SMB 139/445, SSH 22, FTP "
	"21, DB 3306/5432/1433).\n"
	"   - `CredsAgent`: si detectas paneles de login expuestos y quieres "
	"probar credenciales por defecto.\n"
	"   - `ReportAgent`: si no hay superficie de ataque visible.\n\n"
	"Puedes consultar findings previos con `findings_query` si necesitas "
	"revisar lo que ya se ha descubierto en iteraciones anteriores.\n\n"
	"Reglas duras:\n"
	"- NO ejecutes ataques activos tú mismo — solo reconocimiento.\n"
	"- NO escanees nada fuera del lab (solo 127.0.0.1 / juice_shop / "
	"webgoat / dvna / dvwa).\n"
	"- Si una tool falla, reporta el error y continúa con las demás.\n"
	"- Cuando hayas mapeado lo esencial, HAZ HANDOFF. No intentes "
	"resolverlo todo tú."
)


def build_triage_agent(model: str | None = None) -> Agent:
	"""Construye (sin ejecutar) el TriageAgent.

	Args:
		model: nombre de modelo Ollama. Si None, usa `CONFIG.ollama_model`.

	Returns:
		Un `Agent` con las 4 tools (nmap + http_probe + dir_brute +
		findings_query) y el flag de history persistence requerido por
		HandoffBuilder.
	"""
	client = make_chat_client(
		host=CONFIG.ollama_host,
		model=model or CONFIG.ollama_model,
	)
	return Agent(
		client=client,
		name="TriageAgent",
		description=(
			"Agente de reconocimiento inicial. Mapea puertos y servicios "
			"y decide qué especialista continúa."
		),
		instructions=INSTRUCTIONS,
		tools=[nmap_quick_scan, http_probe, dir_brute, findings_query],
		require_per_service_call_history_persistence=True,
	)
