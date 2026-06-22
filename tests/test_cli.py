"""Tests de la CLI de Nexus (Typer + Rich).

- No invocamos al LLM: `recon` se testea sólo como "que el comando existe y
  figura en el help"; la ejecución e2e es Task #26.
- Para `findings list/clear` usamos una DB SQLite temporal y parcheamos
  `make_engine` en `nexus.__main__` para redirigir la ruta de la CLI.

Ejecución:
	pytest tests/test_cli.py -v
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest
from rich.console import Console
from typer.testing import CliRunner

import nexus.__main__ as cli_main
from nexus.models.finding import Finding
from nexus.storage import list_all, make_engine, save_many

runner = CliRunner()


@pytest.fixture(autouse=True)
def wide_console(monkeypatch: pytest.MonkeyPatch) -> None:
	"""Fuerza a Rich un ancho de 200 cols para que no trunque en tests.

	CliRunner redirige stdout a un buffer sin tty → Rich usa width=80 por
	defecto y colapsa la columna sin `width=` explícito (Title) a ancho 0.
	En terminal real (120+ cols) la tabla se ve bien; aquí forzamos margen.
	"""
	monkeypatch.setattr(cli_main, "console", Console(width=200))


@pytest.fixture
def tmp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
	"""Crea DB temporal y redirige `make_engine` de la CLI a ella."""
	db_path = tmp_path / "findings.sqlite3"
	real = make_engine

	def _patched(*args, **kwargs):
		# La CLI llama `make_engine()` sin argumentos → forzamos tmp DB.
		if not args and "db_path" not in kwargs:
			return real(db_path)
		return real(*args, **kwargs)

	monkeypatch.setattr(cli_main, "make_engine", _patched)
	return db_path


def _seed(db_path: Path, items: list[Finding]) -> None:
	engine = make_engine(db_path)
	save_many(engine, items)


# =============================================================================
# Comandos básicos (no tocan DB ni LLM)
# =============================================================================

def test_version_ok() -> None:
	result = runner.invoke(cli_main.app, ["version"])
	assert result.exit_code == 0
	assert "Nexus" in result.stdout


def test_help_lists_new_commands() -> None:
	result = runner.invoke(cli_main.app, ["--help"])
	assert result.exit_code == 0
	assert "recon" in result.stdout
	assert "findings" in result.stdout


def test_findings_help_lists_list_and_clear() -> None:
	result = runner.invoke(cli_main.app, ["findings", "--help"])
	assert result.exit_code == 0
	assert "list" in result.stdout
	assert "clear" in result.stdout


# =============================================================================
# findings list
# =============================================================================

def test_findings_list_empty(tmp_db: Path) -> None:
	result = runner.invoke(cli_main.app, ["findings", "list"])
	assert result.exit_code == 0
	assert "Sin findings" in result.stdout


def test_findings_list_shows_entries(tmp_db: Path) -> None:
	_seed(tmp_db, [
		Finding(
			tool="nmap", category="net", severity="high",
			title="Puerto 445 (SMB) abierto",
			description="desc", target="127.0.0.1",
			evidence="ev",
		),
		Finding(
			tool="http_probe", category="web", severity="low",
			title="Falta X-Frame-Options",
			description="desc", target="http://127.0.0.1:3000",
			evidence="ev",
		),
	])
	result = runner.invoke(cli_main.app, ["findings", "list"])
	assert result.exit_code == 0
	assert "Puerto 445" in result.stdout
	assert "X-Frame-Options" in result.stdout


def test_findings_list_filter_by_severity(tmp_db: Path) -> None:
	_seed(tmp_db, [
		Finding(tool="t", category="web", severity="critical",
			title="Crit title", description="d", target="http://x", evidence="ev"),
		Finding(tool="t", category="web", severity="low",
			title="Low title", description="d", target="http://x", evidence="ev"),
	])
	result = runner.invoke(
		cli_main.app, ["findings", "list", "--severity", "critical"]
	)
	assert result.exit_code == 0
	assert "Crit title" in result.stdout
	assert "Low title" not in result.stdout


def test_findings_list_invalid_severity_exits_1(tmp_db: Path) -> None:
	result = runner.invoke(
		cli_main.app, ["findings", "list", "--severity", "bogus"]
	)
	assert result.exit_code == 1
	assert "inválida" in result.stdout.lower()


def test_findings_list_filter_by_target(tmp_db: Path) -> None:
	_seed(tmp_db, [
		Finding(tool="t", category="web", severity="low",
			title="alpha-finding", description="d", target="http://x", evidence="ev"),
		Finding(tool="t", category="web", severity="low",
			title="beta-finding", description="d", target="http://y", evidence="ev"),
	])
	result = runner.invoke(
		cli_main.app, ["findings", "list", "--target", "http://x"]
	)
	assert result.exit_code == 0
	assert "alpha-finding" in result.stdout
	assert "beta-finding" not in result.stdout


def test_findings_list_limit(tmp_db: Path) -> None:
	_seed(tmp_db, [
		Finding(tool="t", category="web", severity="info",
			title=f"row-{i:03d}",
			description="d", target="http://x", evidence="ev")
		for i in range(10)
	])
	result = runner.invoke(cli_main.app, ["findings", "list", "--limit", "3"])
	assert result.exit_code == 0
	# Cuenta cuántas "row-NNN" aparecen — debería ser 3.
	count = sum(1 for line in result.stdout.splitlines() if "row-" in line)
	assert count == 3


# =============================================================================
# findings clear
# =============================================================================

def test_findings_clear_with_yes(tmp_db: Path) -> None:
	_seed(tmp_db, [
		Finding(tool="t", category="web", severity="low",
			title="x", description="d", target="http://x", evidence="ev"),
		Finding(tool="t", category="web", severity="low",
			title="y", description="d", target="http://x", evidence="ev"),
	])
	result = runner.invoke(cli_main.app, ["findings", "clear", "--yes"])
	assert result.exit_code == 0
	assert "Eliminados 2" in result.stdout
	# La DB debe quedar vacía.
	assert list_all(make_engine(tmp_db)) == []


def test_findings_clear_cancelled(tmp_db: Path) -> None:
	_seed(tmp_db, [
		Finding(tool="t", category="web", severity="low",
			title="keep", description="d", target="http://x", evidence="ev"),
	])
	# Responder "n" al typer.confirm.
	result = runner.invoke(cli_main.app, ["findings", "clear"], input="n\n")
	assert result.exit_code == 0
	assert "Cancelado" in result.stdout
	# La DB sigue con la entrada.
	assert len(list_all(make_engine(tmp_db))) == 1


def test_findings_clear_empty_ok(tmp_db: Path) -> None:
	result = runner.invoke(cli_main.app, ["findings", "clear", "--yes"])
	assert result.exit_code == 0
	assert "Eliminados 0" in result.stdout
