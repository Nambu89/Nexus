"""Validación manual de `sqli_probe` contra Juice Shop real.

FUERA DE pytest (no se ejecuta en CI). Objetivo: comprobar que la tool, que
en CI sólo ve `MockTransport`, funciona contra un target vivo con todas sus
rarezas (CSRF tokens regenerándose, timings variables, bodies grandes...).

Requisitos previos:
- Docker Desktop arrancado.
- Lab levantado: `docker compose up -d juice-shop` (o `./lab.ps1`).
- Espera 20-30s tras arrancar (healthcheck del compose) para que Juice Shop
  termine su bootstrap interno.

Uso:
    python scripts/validate_sqli_probe.py

Qué hace:
1. Chequea que Juice Shop responde en http://127.0.0.1:3000.
2. Ataca 3 endpoints conocidos (login, products search, root como control).
3. Persiste los findings en la DB (findings.db) — mismo path que usaría el
   WebAgent en un pentest real. Así ambos escenarios convergen.
4. Imprime una tabla Rich por caso + resumen.
5. Vuelca TODO a `scripts/validate_sqli_probe_output.json` con raw_output
   incluido (útil para diffear entre runs si tocamos payloads).

Exit codes:
- 0: script corrió sin explosiones (detecte o no vulnerabilidades).
- 1: lab no responde — Juice Shop caído o aún warming-up.
- 2: excepción interna durante la ejecución de un probe.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from rich.console import Console
from rich.table import Table

from nexus.models.finding import Finding
from nexus.storage import make_engine, save_many
from nexus.tools.sqli_probe.core import probe

# =============================================================================
# Configuración
# =============================================================================

JUICE_SHOP_BASE = "http://127.0.0.1:3000"
OUTPUT_JSON = Path(__file__).parent / "validate_sqli_probe_output.json"

# Paleta consistente con src/nexus/__main__.py para que el output visual del
# script case con la CLI de Fase 1.
_SEVERITY_STYLES: dict[str, str] = {
	"critical": "bold red",
	"high": "red",
	"medium": "yellow",
	"low": "cyan",
	"info": "dim",
}


# =============================================================================
# Helpers
# =============================================================================


def _check_lab_alive(console: Console) -> bool:
	"""GET al / de Juice Shop. Devuelve False si no está listo."""
	console.print(f"[dim]Chequeando lab en {JUICE_SHOP_BASE}...[/]")
	try:
		r = httpx.get(JUICE_SHOP_BASE, timeout=5.0)
	except httpx.HTTPError as ex:
		console.print(
			f"[red]Lab no responde:[/] {type(ex).__name__}: {ex}\n"
			"[yellow]Arranca el lab con `docker compose up -d juice-shop` "
			"y espera 20-30s al warm-up.[/]"
		)
		return False
	if r.status_code >= 500:
		console.print(
			f"[red]Juice Shop devolvió {r.status_code} — aún inicializando.[/]\n"
			"[yellow]Espera unos segundos y vuelve a ejecutar.[/]"
		)
		return False
	console.print(f"[green]OK[/] — Juice Shop responde HTTP {r.status_code}.\n")
	return True


def _run_case(
	console: Console,
	*,
	name: str,
	url: str,
	method: str = "GET",
	body: dict[str, Any] | None = None,
	expected: str,
) -> dict[str, Any]:
	"""Ejecuta un caso, persiste findings, imprime tabla y devuelve dict para JSON."""
	console.rule(f"[bold cyan]{name}[/]")
	console.print(f"[bold]URL:[/] {url}")
	console.print(f"[bold]Método:[/] {method}")
	if body is not None:
		console.print(f"[bold]Body:[/] {json.dumps(body)}")
	console.print(f"[bold]Esperado:[/] {expected}\n")

	try:
		findings: list[Finding] = probe(url, method=method, body=body)
	except Exception as ex:  # noqa: BLE001
		console.print(f"[red]Excepción durante probe:[/] {type(ex).__name__}: {ex}")
		return {
			"case": name,
			"url": url,
			"method": method,
			"body": body,
			"expected": expected,
			"error": f"{type(ex).__name__}: {ex}",
			"count": 0,
			"findings": [],
		}

	# Persistencia (best-effort). El WebAgent haría lo mismo vía el @tool.
	persist_error: str | None = None
	if findings:
		try:
			engine = make_engine()
			save_many(engine, findings)
		except Exception as ex:  # noqa: BLE001
			persist_error = f"{type(ex).__name__}: {ex}"
			console.print(f"[yellow]Persistencia falló:[/] {persist_error}")

	_print_findings_table(console, findings)

	# Serializamos con raw_output incluido (to_dict() lo omite por peso, pero
	# en el JSON de diff sí queremos verlo).
	serialized_findings = [
		{**f.to_dict(), "raw_output": f.raw_output} for f in findings
	]

	return {
		"case": name,
		"url": url,
		"method": method,
		"body": body,
		"expected": expected,
		"count": len(findings),
		"findings": serialized_findings,
		"persist_error": persist_error,
	}


def _print_findings_table(console: Console, findings: list[Finding]) -> None:
	if not findings:
		console.print("[yellow]Sin findings.[/]\n")
		return

	table = Table(
		title=f"{len(findings)} findings",
		show_lines=False,
		show_header=True,
		header_style="bold",
	)
	table.add_column("#", style="dim", justify="right", width=3)
	table.add_column("Técnica", style="magenta", width=14)
	table.add_column("Severity", width=8)
	table.add_column("Parámetro", style="yellow", width=14)
	table.add_column("Título", overflow="fold")

	for i, f in enumerate(findings, 1):
		technique = f.raw_output.get("technique", "?")
		param = f.raw_output.get("param", "?")
		sev_style = _SEVERITY_STYLES.get(f.severity, "white")
		table.add_row(
			str(i),
			technique,
			f"[{sev_style}]{f.severity}[/]",
			param,
			f.title,
		)
	console.print(table)
	console.print()


def _default_json(value: Any) -> Any:
	"""Serializador auxiliar para `json.dumps`.

	Maneja los pocos tipos que aparecen en findings y no son JSON-nativos:
	datetime (en timestamps) y dataclasses por si algún raw_output incluye una.
	"""
	if isinstance(value, datetime):
		return value.isoformat()
	if is_dataclass(value) and not isinstance(value, type):
		return asdict(value)
	return str(value)  # fallback: cualquier otra cosa a string


# =============================================================================
# Casos de prueba contra Juice Shop
# =============================================================================


def _cases() -> list[dict[str, Any]]:
	"""Define los 3 casos en un lugar para que el `main` sea tonto."""
	return [
		{
			"name": "Login bypass (POST /rest/user/login)",
			"url": f"{JUICE_SHOP_BASE}/rest/user/login",
			"method": "POST",
			"body": {"email": "test@test.com", "password": "test"},
			"expected": (
				"boolean-based en 'email' (' OR 1=1--) y/o error-based. "
				"Ground truth conocido: Juice Shop permite bypass de auth."
			),
		},
		{
			"name": "Product search (GET /rest/products/search)",
			"url": f"{JUICE_SHOP_BASE}/rest/products/search?q=apple",
			"method": "GET",
			"body": None,
			"expected": (
				"error-based en 'q' (SQLite lanza 'SQLITE_ERROR: unrecognized "
				"token' con una comilla) y probablemente boolean-based."
			),
		},
		{
			"name": "Root sin params (control negativo)",
			"url": f"{JUICE_SHOP_BASE}/",
			"method": "GET",
			"body": None,
			"expected": (
				"0 findings — sin query string ni body no hay puntos de "
				"inyección, el probe debería devolver lista vacía."
			),
		},
	]


# =============================================================================
# Main
# =============================================================================


def main() -> int:
	console = Console()
	console.rule("[bold]validate_sqli_probe — Juice Shop[/]", style="cyan")

	if not _check_lab_alive(console):
		return 1

	results: list[dict[str, Any]] = []
	internal_error = False

	for case in _cases():
		result = _run_case(console, **case)
		results.append(result)
		if "error" in result:
			internal_error = True

	# Resumen
	total_findings = sum(r.get("count", 0) for r in results)
	by_severity: dict[str, int] = {}
	for r in results:
		for f in r.get("findings", []):
			sev = f.get("severity", "?")
			by_severity[sev] = by_severity.get(sev, 0) + 1

	console.rule(
		f"[bold]{total_findings} findings totales en {len(results)} casos[/]",
		style="green" if not internal_error else "yellow",
	)
	if by_severity:
		console.print(f"[bold]Por severidad:[/] {by_severity}")

	# Persistencia del JSON completo
	output_doc = {
		"target": JUICE_SHOP_BASE,
		"timestamp": datetime.now(timezone.utc).isoformat(),
		"total_findings": total_findings,
		"by_severity": by_severity,
		"cases": results,
	}
	OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
	OUTPUT_JSON.write_text(
		json.dumps(output_doc, indent=2, ensure_ascii=False, default=_default_json),
		encoding="utf-8",
	)
	console.print(f"\n[dim]JSON completo en:[/] {OUTPUT_JSON}")

	return 2 if internal_error else 0


if __name__ == "__main__":
	sys.exit(main())
