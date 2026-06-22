"""Observabilidad en vivo de ReconAgent con Rich.

Consume `agent.run_stream(prompt)` y va actualizando en tiempo real:
- Header con modelo, target, elapsed total y tokens de razonamiento (qwen3).
- Tabla de tool calls (nmap_quick_scan / http_probe / dir_brute) con status
  (running / done / error), tiempo y nº de findings devueltos por la tool.
- Conteo de findings por severidad (critical..info).
- Panel de salida del agente (últimas `MAX_TEXT_LINES` líneas del stream).

Decisiones:
- El estado vive en `ReconState` (dataclass). El parser `_apply_event` es puro
  (duck-typed: sólo lee atributos estándar de `Content`), así los tests no
  necesitan importar agent_framework.
- El texto del `text_reasoning` (thinking mode) NO se muestra en la UI, sólo
  se cuenta un aproximado de tokens — menos ruido, misma señal de "está
  pensando mucho".
- Emparejamos `function_result` con `function_call` por nombre sobre el último
  ToolCall en estado `running` — suficiente para Ollama que va secuencial.
- `render(state)` se llama tras cada batch de updates y se pasa a `Live.update`.
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Literal

from rich.console import Console, Group, RenderableType
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from nexus.agents.recon import _host_from_url, build_recon_agent
from nexus.config import CONFIG
from nexus.ui.common import (
	MAX_ARGS_LEN,
	SEVERITY_ORDER,
	SEVERITY_STYLES,
	_fmt_args,
	_parse_tool_severities,
)

# Re-exportados por side-effect del import de arriba para compatibilidad con
# `tests/test_ui_live.py`, que importa _fmt_args y _parse_tool_severities
# desde nexus.ui.live. Dejando esto aquí evitamos tocar los tests existentes.
__all__ = [
	"MAX_ARGS_LEN",
	"SEVERITY_ORDER",
	"SEVERITY_STYLES",
	"_fmt_args",
	"_parse_tool_severities",
	"ReconState",
	"ToolCall",
	"_apply_event",
	"render",
	"run_recon_live",
]

ToolStatus = Literal["running", "done", "error"]

MAX_TEXT_LINES = 20
# Heurística: ~4 chars por token en modelos occidentales. Aproximación es aceptable.
REASONING_CHARS_PER_TOKEN = 4


# =============================================================================
# State
# =============================================================================

@dataclass
class ToolCall:
	name: str
	args_display: str
	status: ToolStatus = "running"
	started_at: float = 0.0
	elapsed: float = 0.0
	findings: int = 0
	severities: Counter[str] = field(default_factory=Counter)
	error: str | None = None


@dataclass
class ReconState:
	target: str
	model: str
	start_time: float
	tool_calls: list[ToolCall] = field(default_factory=list)
	text_buffer: str = ""
	reasoning_tokens: int = 0

	@property
	def elapsed(self) -> float:
		return time.monotonic() - self.start_time

	@property
	def total_severities(self) -> Counter[str]:
		total: Counter[str] = Counter()
		for tc in self.tool_calls:
			total.update(tc.severities)
		return total

	@property
	def text_tail(self) -> str:
		lines = self.text_buffer.splitlines()
		return "\n".join(lines[-MAX_TEXT_LINES:])


# =============================================================================
# Parsing puro (sin Rich, duck-typed sobre Content)
#
# _fmt_args y _parse_tool_severities viven en nexus.ui.common — aquí se
# importan arriba y quedan re-exportados para los tests existentes.
# =============================================================================


def _apply_event(state: ReconState, content: Any, now: float) -> None:
	"""Aplica un `Content`-event del stream al `ReconState`.

	Duck-typed: sólo lee `.type`, `.text`, `.name`, `.arguments`, `.result`,
	`.exception`. Los tests usan un `FakeContent` sin importar agent_framework.
	"""
	ctype = getattr(content, "type", None)

	if ctype == "text":
		state.text_buffer += getattr(content, "text", "") or ""
		return

	if ctype == "text_reasoning":
		text = getattr(content, "text", "") or ""
		if text:
			state.reasoning_tokens += max(1, len(text) // REASONING_CHARS_PER_TOKEN)
		return

	if ctype == "function_call":
		state.tool_calls.append(
			ToolCall(
				name=getattr(content, "name", None) or "?",
				args_display=_fmt_args(getattr(content, "arguments", None)),
				started_at=now,
			)
		)
		return

	if ctype == "function_result":
		name = getattr(content, "name", None)
		exception = getattr(content, "exception", None)
		result = getattr(content, "result", None)
		for tc in reversed(state.tool_calls):
			if tc.status != "running":
				continue
			if name is not None and tc.name != name:
				continue
			tc.elapsed = now - tc.started_at
			if exception:
				tc.status = "error"
				tc.error = str(exception)
			else:
				tc.status = "done"
				tc.severities = _parse_tool_severities(result)
				tc.findings = sum(tc.severities.values())
			break


# =============================================================================
# Render (Rich)
# =============================================================================

def _render_header(state: ReconState) -> Text:
	reasoning = (
		f"   [dim]Reasoning: ~{state.reasoning_tokens} tokens[/]"
		if state.reasoning_tokens > 0
		else ""
	)
	return Text.from_markup(
		f"[bold]Modelo:[/] {state.model}   "
		f"[bold]Target:[/] {state.target}   "
		f"[bold]Elapsed:[/] {state.elapsed:6.1f}s"
		f"{reasoning}"
	)


def _render_tool_calls(state: ReconState, now: float) -> Panel:
	tbl = Table(expand=True, show_header=True, header_style="bold")
	tbl.add_column("", width=3)
	tbl.add_column("Tool", width=20)
	tbl.add_column("Args", overflow="fold")
	tbl.add_column("Elapsed", justify="right", width=9)
	tbl.add_column("Findings", justify="right", width=9)

	if not state.tool_calls:
		tbl.add_row("-", "[dim]esperando primer tool call...[/]", "", "", "")
	else:
		for tc in state.tool_calls:
			if tc.status == "running":
				icon = "[yellow]◉[/]"
				elapsed = f"{now - tc.started_at:5.1f}s"
				finds = "[dim]...[/]"
			elif tc.status == "done":
				icon = "[green]✓[/]"
				elapsed = f"{tc.elapsed:5.1f}s"
				finds = str(tc.findings)
			else:
				icon = "[red]✗[/]"
				elapsed = f"{tc.elapsed:5.1f}s"
				finds = "[red]err[/]"
			tbl.add_row(icon, tc.name, tc.args_display, elapsed, finds)
	return Panel(tbl, title="Tool calls", border_style="cyan")


def _render_severities(state: ReconState) -> Panel:
	total = state.total_severities
	parts = [
		f"[{SEVERITY_STYLES[sev]}]{sev}[/]: [bold]{total.get(sev, 0)}[/]"
		for sev in SEVERITY_ORDER
	]
	return Panel(
		Text.from_markup("   ".join(parts)),
		title="Findings por severidad",
		border_style="magenta",
	)


def _render_text_tail(state: ReconState) -> Panel:
	tail = state.text_tail or "[dim](esperando respuesta del agente...)[/]"
	return Panel(
		Text.from_markup(tail),
		title=f"Salida del agente (últimas {MAX_TEXT_LINES} líneas)",
		border_style="white",
	)


def render(state: ReconState) -> RenderableType:
	"""Construye el Renderable completo desde el ReconState."""
	now = time.monotonic()
	return Group(
		_render_header(state),
		_render_tool_calls(state, now),
		_render_severities(state),
		_render_text_tail(state),
	)


# =============================================================================
# Entry point
# =============================================================================

async def run_recon_live(
	target: str | None = None,
	model: str | None = None,
	console: Console | None = None,
) -> ReconState:
	"""Ejecuta ReconAgent en streaming y pinta la UI Rich en vivo.

	Args:
		target: URL o host del target. Si None, usa `CONFIG.juice_shop_url`.
		model: modelo Ollama. Si None, usa `CONFIG.ollama_model`.
		console: Console Rich a usar (útil para tests / captura).

	Returns:
		`ReconState` final — incluye text_buffer completo, tool_calls y severities.
	"""
	target_url = target or CONFIG.juice_shop_url
	host = _host_from_url(target_url)
	model_name = model or CONFIG.ollama_model

	state = ReconState(
		target=target_url,
		model=model_name,
		start_time=time.monotonic(),
	)

	agent = build_recon_agent(model=model_name)
	prompt = (
		f"Haz reconocimiento completo del target del lab.\n"
		f"- Host/IP para nmap: {host}\n"
		f"- URL base para http_probe y dir_brute: {target_url}\n"
		"Sigue el flujo recomendado y al final dame un resumen por severidad."
	)

	with Live(
		render(state),
		console=console,
		refresh_per_second=8,
		transient=False,
	) as live:
		async for update in agent.run(prompt, stream=True):
			for content in update.contents:
				_apply_event(state, content, time.monotonic())
			live.update(render(state))

	return state


def main() -> None:
	"""Entry-point síncrono para invocar desde la CLI."""
	console = Console()
	console.print(
		f"[bold]Iniciando ReconAgent (live)[/] — "
		f"modelo: {CONFIG.ollama_model}, target: {CONFIG.juice_shop_url}"
	)
	state = asyncio.run(run_recon_live(console=console))
	console.print("\n[bold]=== Respuesta final del agente ===[/]\n")
	console.print(state.text_buffer or "[dim](sin texto)[/]")


if __name__ == "__main__":
	main()
