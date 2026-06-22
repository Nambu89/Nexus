"""CLI principal de Nexus (Typer + Rich)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, get_args

import typer
from rich.console import Console
from rich.table import Table

from nexus import __version__
from nexus.agents.hello_world import run_hello_world
from nexus.config import CONFIG
from nexus.models.finding import Severity, normalize_target
from nexus.reporting import write_report
from nexus.reporting.generator import build_html_report, build_markdown_report, read_audit
from nexus.reporting.writer import write_report_html
from nexus.storage import (
	clear as clear_findings,
	list_all,
	list_by_severity,
	list_by_target,
	make_engine,
)
from nexus.ui.common import SEVERITY_ORDER as _PENTEST_SEVERITY_ORDER
from nexus.ui.live import run_recon_live
from nexus.ui.pentest_live import run_pentest_live

app = typer.Typer(
	name="nexus",
	help="Adversary emulation lab orchestrated by AI agents.",
	no_args_is_help=True,
)
findings_app = typer.Typer(
	name="findings",
	help="Consulta y administración de findings persistidos en SQLite.",
	no_args_is_help=True,
)
app.add_typer(findings_app, name="findings")

console = Console()

_SEVERITY_STYLES: dict[str, str] = {
	"critical": "bold red",
	"high": "red",
	"medium": "yellow",
	"low": "cyan",
	"info": "dim",
}
_VALID_SEVERITIES: frozenset[str] = frozenset(get_args(Severity))


@app.command()
def version() -> None:
	"""Muestra la versión de Nexus."""
	console.print(f"[bold cyan]Nexus[/] {__version__} — Fase 0")


@app.command()
def config() -> None:
	"""Muestra la configuración cargada (Ollama + targets)."""
	table = Table(title="Configuración de Nexus", show_lines=True)
	table.add_column("Clave", style="cyan", no_wrap=True)
	table.add_column("Valor", style="white")

	table.add_row("OLLAMA_HOST", CONFIG.ollama_host)
	table.add_row("OLLAMA_MODEL", CONFIG.ollama_model)
	table.add_row("OLLAMA_MODEL_FALLBACK", CONFIG.ollama_model_fallback)
	table.add_row("Juice Shop", CONFIG.juice_shop_url)
	table.add_row("DVWA", CONFIG.dvwa_url)
	table.add_row("WebGoat", CONFIG.webgoat_url)
	table.add_row("DVNA", CONFIG.dvna_url)
	table.add_row("DB path", str(CONFIG.db_path))

	console.print(table)


@app.command()
def hello(
	target: str = typer.Option(
		None,
		"--target",
		"-t",
		help="URL o host del target. Por defecto: Juice Shop del .env.",
	),
	model: str = typer.Option(
		None,
		"--model",
		"-m",
		help="Modelo Ollama a usar. Por defecto: OLLAMA_MODEL del .env.",
	),
) -> None:
	"""Ejecuta el ReconAgent hello-world de Fase 0."""
	active_model = model or CONFIG.ollama_model
	active_target = target or CONFIG.juice_shop_url
	console.print(
		f"[bold cyan]Nexus[/] — hello-world | modelo [yellow]{active_model}[/] "
		f"| target [green]{active_target}[/]"
	)
	output = asyncio.run(run_hello_world(target=active_target, model=active_model))
	console.rule("[bold]Respuesta del agente[/]")
	console.print(output)


@app.command("smoke-models")
def smoke_models(
	target: str = typer.Option(
		"127.0.0.1",
		"--target",
		"-t",
		help="Host a usar en el smoke test (default: 127.0.0.1).",
	),
) -> None:
	"""Prueba OLLAMA_MODEL y OLLAMA_MODEL_FALLBACK con la tool nmap.

	Reporta cuál de los dos invoca la tool correctamente.
	"""
	from nexus.agents.hello_world import run_hello_world as _run  # import tardío

	models = [CONFIG.ollama_model, CONFIG.ollama_model_fallback]
	results: dict[str, str] = {}

	for m in models:
		console.rule(f"[bold yellow]Probando modelo: {m}[/]")
		try:
			output = asyncio.run(_run(target=target, model=m))
			results[m] = output
			console.print(output)
		except Exception as exc:  # noqa: BLE001  (queremos capturar cualquier fallo)
			err = f"[ERROR] {type(exc).__name__}: {exc}"
			results[m] = err
			console.print(f"[red]{err}[/]")

	console.rule("[bold]Resumen[/]")
	table = Table(show_lines=True)
	table.add_column("Modelo", style="cyan")
	table.add_column("Longitud respuesta", justify="right")
	table.add_column("¿Menciona nmap?", justify="center")
	for m, out in results.items():
		mentions_nmap = "sí" if "nmap" in out.lower() or "puerto" in out.lower() else "no"
		table.add_row(m, str(len(out)), mentions_nmap)
	console.print(table)


@app.command()
def recon(
	target: str = typer.Option(
		None,
		"--target",
		"-t",
		help="URL o host del target. Por defecto: Juice Shop del .env.",
	),
	model: str = typer.Option(
		None,
		"--model",
		"-m",
		help="Modelo Ollama a usar. Por defecto: OLLAMA_MODEL del .env.",
	),
) -> None:
	"""Ejecuta ReconAgent (Fase 1) con observabilidad en vivo.

	Encadena nmap_quick_scan + http_probe + dir_brute, persiste findings en la
	DB y muestra panel Rich con tool calls, findings por severidad y salida
	del agente en tiempo real.
	"""
	active_model = model or CONFIG.ollama_model
	active_target = target or CONFIG.juice_shop_url
	console.print(
		f"[bold cyan]Nexus[/] — recon | modelo [yellow]{active_model}[/] "
		f"| target [green]{active_target}[/]"
	)
	state = asyncio.run(
		run_recon_live(
			target=active_target,
			model=active_model,
			console=console,
		)
	)
	console.rule("[bold]Respuesta final del agente[/]")
	console.print(state.text_buffer or "[dim](sin texto)[/]")


@app.command()
def pentest(
	target: str = typer.Argument(
		...,
		help="URL o host del target (p. ej. http://127.0.0.1:3000). Debe ser un lab aislado.",
	),
	model: str = typer.Option(
		None,
		"--model",
		"-m",
		help="Modelo Ollama a usar. Por defecto: OLLAMA_MODEL del .env.",
	),
	no_stream: bool = typer.Option(
		False,
		"--no-stream",
		help="Silencia la timeline en vivo; sólo imprime el reporte final y summary.",
	),
	reports_dir: Path = typer.Option(
		Path("./reports"),
		"--reports-dir",
		help="Carpeta donde persistir el .md del reporte (se crea si no existe).",
	),
) -> None:
	"""Ejecuta un pentest completo multi-agente contra `target` (Fase 2).

	Orquesta el workflow Handoff: Triage → Web/Creds/Network → Reporter.
	Emite una timeline en vivo con cada tool call, persiste findings en la DB
	y guarda el reporte markdown final en disco. Al terminar imprime un
	summary con counts por severidad y path del reporte.

	Aviso: úsalo exclusivamente contra el lab aislado en 127.0.0.1. No apuntes
	estas herramientas contra sistemas en producción ni ajenos.
	"""
	active_model = model or CONFIG.ollama_model
	normalized_target = _validate_pentest_target(target)

	state = asyncio.run(
		run_pentest_live(
			target=normalized_target,
			model=active_model,
			console=console,
			no_stream=no_stream,
		)
	)

	# Persistencia del reporte a disco — si ReportAgent emitió markdown.
	report_path: Path | None = None
	if state.report_markdown.strip():
		report_path = write_report(
			state.report_markdown,
			target=normalized_target,
			reports_dir=reports_dir,
		)

	_print_pentest_summary(state, report_path=report_path)


def _validate_pentest_target(target: str) -> str:
	"""Validación defensiva del target antes de arrancar el workflow.

	Rechaza strings vacíos. Si falta el esquema, asume `http://` y normaliza.
	No hace resolución DNS — confiamos en que el usuario sabe lo que lanza.
	"""
	target = target.strip()
	if not target:
		console.print("[red]Target vacío. Proporciona una URL o host.[/]")
		raise typer.Exit(1)
	# Si no tiene esquema, lo prefijamos con http://. urlparse() sin esquema
	# mete todo en .path y eso confunde al slugger.
	if "://" not in target:
		target = f"http://{target}"
	return target


def _print_pentest_summary(state: Any, *, report_path: Path | None) -> None:
	"""Panel final con target, elapsed, findings por severity y path del reporte."""
	duration = state.elapsed
	sev = state.total_severities
	total = sum(sev.values())

	console.rule("[bold]Pentest completado[/]", style="green")

	# Tabla compacta con los datos "cortos". El path del reporte NO entra
	# aquí porque Rich lo trunca con `…` cuando es largo — lo mostramos
	# aparte en una línea propia que puede wrappear sin perder info.
	table = Table(show_header=False, box=None, padding=(0, 2))
	table.add_column("Clave", style="bold")
	table.add_column("Valor")
	table.add_row("Target", state.target)
	table.add_row("Modelo", state.model)
	table.add_row("Duración", f"{duration:.1f}s")
	table.add_row("Total findings", str(total))
	console.print(table)

	# Breakdown por severidad — sólo las que tienen count > 0.
	if total > 0:
		console.print()
		parts = []
		for s in _PENTEST_SEVERITY_ORDER:
			n = sev.get(s, 0)
			if n > 0:
				parts.append(f"[{_SEVERITY_STYLES[s]}]{s}[/]: [bold]{n}[/]")
		console.print("  ".join(parts))

	# Path del reporte — en línea propia, con wrapping natural si es largo.
	# Rich respeta el path completo en `console.print(str)` sin truncar.
	console.print()
	if report_path is not None:
		console.print(f"[bold]Reporte guardado en:[/] {report_path}")
	else:
		console.print("[yellow]Reporte no emitido por el agente.[/]")

	# Si hubo reporte, lo imprimimos al final para que sea lo último que
	# ve el usuario tras el summary. Así queda fresco en pantalla.
	if state.report_markdown.strip():
		console.rule("[bold]Reporte[/]", style="cyan")
		console.print(state.report_markdown)


@findings_app.command("list")
def findings_list(
	target: str = typer.Option(
		None,
		"--target",
		"-t",
		help="Filtra por target exacto (p. ej. http://127.0.0.1:3000/).",
	),
	severity: str = typer.Option(
		None,
		"--severity",
		"-s",
		help="Filtra por severidad: critical/high/medium/low/info.",
	),
	limit: int = typer.Option(
		50,
		"--limit",
		"-n",
		help="Máximo de filas a mostrar (default: 50).",
	),
) -> None:
	"""Lista findings persistidos en la DB, ordenados del más reciente."""
	if severity is not None and severity not in _VALID_SEVERITIES:
		console.print(
			f"[red]Severity inválida: {severity!r}. "
			f"Usa una de: {sorted(_VALID_SEVERITIES)}[/]"
		)
		raise typer.Exit(1)

	# Normalizamos el target del filtro con la MISMA función que aplica Finding
	# en __post_init__, para que los match en DB sean consistentes.
	if target:
		target = normalize_target(target)

	engine = make_engine()
	if target and severity:
		items = [f for f in list_by_target(engine, target) if f.severity == severity]
	elif target:
		items = list_by_target(engine, target)
	elif severity:
		items = list_by_severity(engine, severity)  # type: ignore[arg-type]
	else:
		items = list_all(engine)

	items = items[:limit]

	if not items:
		console.print("[dim]Sin findings con esos filtros.[/]")
		return

	table = Table(
		title=f"Findings ({len(items)})",
		show_lines=False,
		show_header=True,
		header_style="bold",
	)
	table.add_column("#", style="dim", justify="right", width=4)
	table.add_column("Tool", style="cyan", width=16)
	table.add_column("Severity", width=10)
	table.add_column("Target", style="green", width=30, overflow="fold")
	table.add_column("Title", overflow="fold")
	table.add_column("When", style="dim", width=16)

	for i, f in enumerate(items, 1):
		sev_style = _SEVERITY_STYLES.get(f.severity, "white")
		table.add_row(
			str(i),
			f.tool,
			f"[{sev_style}]{f.severity}[/]",
			f.target or "-",
			f.title,
			f.timestamp.strftime("%Y-%m-%d %H:%M"),
		)
	console.print(table)


@findings_app.command("clear")
def findings_clear(
	yes: bool = typer.Option(
		False,
		"--yes",
		"-y",
		help="Saltar confirmación interactiva.",
	),
) -> None:
	"""Vacía la tabla `findings` de la DB (irreversible)."""
	engine = make_engine()
	if not yes:
		confirmed = typer.confirm(
			"Esto borrará TODOS los findings de la DB. ¿Continuar?"
		)
		if not confirmed:
			console.print("[yellow]Cancelado. No se ha borrado nada.[/]")
			return
	count = clear_findings(engine)
	console.print(f"[green]Eliminados {count} findings.[/]")


@app.command()
def report(
	audit: bool = typer.Option(
		False, "--audit", help="Adjunta apéndice del audit-trail (prueba HITL)."
	),
	reports_dir: Path = typer.Option(
		Path("./reports"), "--reports-dir", help="Carpeta destino del reporte."
	),
) -> None:
	"""Genera el reporte OWASP (markdown + HTML) de los findings en la DB."""
	findings = list_all(make_engine())
	if not findings:
		console.print("[yellow]Sin findings en la DB. Nada que reportar.[/yellow]")
		return
	audit_entries = read_audit(CONFIG.audit_path) if audit else None
	now = datetime.now(timezone.utc)
	md = build_markdown_report(findings, generated_at=now, audit=audit_entries)
	html_body = build_html_report(findings, generated_at=now, audit=audit_entries)
	target = findings[0].target
	md_path = write_report(md, target=target, reports_dir=reports_dir, now=now)
	html_path = write_report_html(html_body, target=target, reports_dir=reports_dir, now=now)
	console.print(f"[green]Markdown:[/green] {md_path}")
	console.print(f"[green]HTML:[/green]     {html_path}")


if __name__ == "__main__":
	app()
