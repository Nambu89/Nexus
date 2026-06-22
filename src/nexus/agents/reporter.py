"""ReportAgent — consolidación y salida del workflow.

Fase 2 (G.1) — esqueleto. Las tools reales (`report_markdown` y
`report_html`) llegan en Milestone F. Mientras tanto el agent tiene sólo
`findings_query`, con lo que su "reporte" en smoke tests será el texto
que el LLM genere a partir del listado — suficiente para validar la
topología Handoff antes de construir los renderers.

Este es el agente terminal: no hace handoff a nadie. El workflow termina
cuando él emita su respuesta (ver `agents/pentest.py` → termination
condition).
"""

from __future__ import annotations

from agent_framework import Agent

from nexus.config import CONFIG
from nexus.llm import make_chat_client
from nexus.tools.meta import findings_query


INSTRUCTIONS = (
	"Eres el agente de reportería de Nexus. Recibes el control cuando "
	"el pentest ha terminado (o cuando Triage decide que no hay más que "
	"hacer).\n\n"
	"Tu trabajo:\n"
	"1. Consulta TODOS los findings con `findings_query` (sin filtros, "
	"limit=100 o más si hace falta).\n"
	"2. [Fase 2 en progreso] Próximamente: `report_markdown` y "
	"`report_html` para generar los reportes persistentes.\n"
	"3. Mientras los renderers no existan, genera un resumen textual "
	"en castellano:\n"
	"   - Agrupa findings por severidad (critical → info).\n"
	"   - Cita evidencia concreta para los critical / high.\n"
	"   - Da recomendaciones accionables.\n\n"
	"NO hagas handoff a nadie. El workflow termina contigo."
)


def build_report_agent(model: str | None = None) -> Agent:
	"""Construye el ReportAgent listo para HandoffBuilder."""
	client = make_chat_client(
		host=CONFIG.ollama_host,
		model=model or CONFIG.ollama_model,
	)
	return Agent(
		client=client,
		name="ReportAgent",
		description=(
			"Agente terminal: consolida findings y genera el reporte "
			"final. Sin handoffs salientes."
		),
		instructions=INSTRUCTIONS,
		tools=[findings_query],
		require_per_service_call_history_persistence=True,
	)
