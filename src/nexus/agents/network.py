"""NetworkAgent — especialista en red e infraestructura.

Fase 2 (G.1) — esqueleto. Las tools propias (banner_vuln_matcher, smb_enum,
ssl_inspect) llegan en Milestone D. Mientras tanto puede reutilizar
`nmap_quick_scan` para re-enumerar si el Triage paso por alto algún
puerto, y `findings_query` para consultar el estado compartido.
"""

from __future__ import annotations

from agent_framework import Agent

from nexus.config import CONFIG
from nexus.llm import make_chat_client
from nexus.tools.meta import findings_query
from nexus.tools.nmap import nmap_quick_scan


INSTRUCTIONS = (
	"Eres el especialista en red e infraestructura de Nexus. Te llega "
	"el control cuando hay puertos no-web abiertos (SMB 139/445, SSH 22, "
	"FTP 21, DB 3306/5432/1433, Telnet 23, RPC 135, etc.).\n\n"
	"Tu trabajo:\n"
	"1. Consulta findings con `findings_query` para ver qué servicios y "
	"versiones detectó nmap.\n"
	"2. Re-escanea con `nmap_quick_scan` si necesitas confirmación sobre "
	"un puerto concreto.\n"
	"3. [Fase 2 en progreso] Próximamente: `banner_vuln_matcher` (CVEs "
	"por banner/versión), `smb_enum` (shares, null sessions, usuarios) y "
	"`ssl_inspect` (certificados, ciphers débiles, vulns TLS).\n"
	"4. Haz handoff:\n"
	"   - `CredsAgent`: si SMB permite null sessions o hay servicios "
	"autenticados que merecen probar default creds.\n"
	"   - `TriageAgent`: si necesitas que re-enumere otra zona.\n"
	"   - `ReportAgent`: cuando termines.\n\n"
	"Reglas duras:\n"
	"- No ejecutes exploits activos: solo banner-grabbing y "
	"enumeración pasiva.\n"
	"- Todo contra el lab aislado únicamente."
)


def build_network_agent(model: str | None = None) -> Agent:
	"""Construye el NetworkAgent listo para HandoffBuilder."""
	client = make_chat_client(
		host=CONFIG.ollama_host,
		model=model or CONFIG.ollama_model,
	)
	return Agent(
		client=client,
		name="NetworkAgent",
		description=(
			"Especialista en red: banner-CVE matching, SMB enum, TLS "
			"inspect. Para puertos no-web."
		),
		instructions=INSTRUCTIONS,
		tools=[nmap_quick_scan, findings_query],
		require_per_service_call_history_persistence=True,
	)
