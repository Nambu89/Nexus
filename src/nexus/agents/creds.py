"""CredsAgent — especialista en ataques sobre credenciales.

Fase 2 (G.1) — esqueleto. Las tools propias (default_creds_tester,
service_bruteforce) llegan en Milestone E. Mientras tanto el agent
arranca con solo `findings_query` para poder participar en el workflow
sin romper el HandoffBuilder.

El flag `--confirm` del CLI se traducirá en el futuro a interceptar
`service_bruteforce` con `approval_mode="always_require"` (esto es una
capability del decorador `@tool` de AF). Por ahora no hay nada que
confirmar.
"""

from __future__ import annotations

from agent_framework import Agent

from nexus.config import CONFIG
from nexus.llm import make_chat_client
from nexus.tools.meta import findings_query


INSTRUCTIONS = (
	"Eres el especialista en credenciales de Nexus. Te llega el control "
	"cuando hay un servicio protegido con autenticación (login web, SSH, "
	"FTP, SMB, HTTP Basic, DB).\n\n"
	"Prioridad:\n"
	"1. Consulta findings con `findings_query` para saber qué servicios "
	"hay y en qué puertos.\n"
	"2. [Fase 2 en progreso] Próximamente: `default_creds_tester` para "
	"probar credenciales por defecto SIN brute, y `service_bruteforce` "
	"para brute acotado con wordlist corta.\n"
	"3. Detecta lockouts y para si los ves — no fundas el servicio.\n"
	"4. Haz handoff tras un hit válido:\n"
	"   - `WebAgent`: si comprometiste login web y hay que explorar "
	"post-auth.\n"
	"   - `TriageAgent`: si necesitas re-recon tras ganar credenciales.\n"
	"   - `ReportAgent`: cuando termines sin más caminos.\n\n"
	"Reglas duras:\n"
	"- NUNCA brute-force sin wordlists acotadas (max 100 intentos por "
	"servicio).\n"
	"- Todo contra el lab aislado únicamente.\n"
	"- Reporta hits con usuario y servicio exacto — la contraseña puede "
	"quedar redactada si el CLI así lo pide."
)


def build_creds_agent(model: str | None = None) -> Agent:
	"""Construye el CredsAgent listo para HandoffBuilder."""
	client = make_chat_client(
		host=CONFIG.ollama_host,
		model=model or CONFIG.ollama_model,
	)
	return Agent(
		client=client,
		name="CredsAgent",
		description=(
			"Especialista en credenciales: default creds y brute-force "
			"acotado sobre servicios autenticados."
		),
		instructions=INSTRUCTIONS,
		tools=[findings_query],
		require_per_service_call_history_persistence=True,
	)
