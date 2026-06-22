"""Tests de `nexus.reporting.writer`.

Cubrimos:
- Slugificación de targets (URLs, hosts sin esquema, edge cases).
- Formateo del timestamp (compacto, Windows-safe).
- build_report_filename (integración de las dos anteriores).
- write_report (crea carpeta, escribe UTF-8, devuelve path absoluto,
  garantiza newline final).

Todos deterministas — inyectamos `now` explícitamente en los casos que
dependen del timestamp para que el test no esté acoplado al reloj real.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from nexus.reporting.writer import (
	_format_timestamp,
	_slug_target,
	build_report_filename,
	write_report,
)

# =============================================================================
# _slug_target
# =============================================================================


def test_slug_url_con_puerto() -> None:
	assert _slug_target("http://127.0.0.1:3000") == "127-0-0-1-3000"


def test_slug_url_https_con_path() -> None:
	# El path se descarta — sólo el netloc cuenta.
	assert _slug_target("https://example.com/admin/login?q=1") == "example-com"


def test_slug_host_sin_esquema() -> None:
	# urlparse mete "localhost:8080" en .path; el writer lo compensa.
	assert _slug_target("localhost:8080") == "localhost-8080"


def test_slug_target_vacio() -> None:
	assert _slug_target("") == "unknown-target"


def test_slug_solo_caracteres_raros() -> None:
	# Defensivo: si alguien nos pasa basura total, no queremos string vacío
	# (que daría un filename raro tipo "2026-...-.md").
	assert _slug_target("///") == "unknown-target"


def test_slug_lowercase() -> None:
	# Normalizar a minúsculas es útil para que "Example.com" y
	# "example.com" convivan en la misma carpeta como hermanos.
	assert _slug_target("http://EXAMPLE.COM") == "example-com"


# =============================================================================
# _format_timestamp
# =============================================================================


def test_timestamp_utc_aware() -> None:
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)
	assert _format_timestamp(dt) == "2026-04-22T143201Z"


def test_timestamp_sin_caracteres_prohibidos_windows() -> None:
	# Regresión: una vez nos comimos el `:` del isoformat por olvido.
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)
	ts = _format_timestamp(dt)
	for bad in (":", "/", "\\", "?", "*", "<", ">", "|", '"'):
		assert bad not in ts, f"char prohibido en filename Windows: {bad!r}"


def test_timestamp_convierte_a_utc() -> None:
	# Madrid (CEST, +2). 16:32 Madrid == 14:32 UTC.
	madrid = timezone(timedelta(hours=2))
	dt = datetime(2026, 4, 22, 16, 32, 1, tzinfo=madrid)
	assert _format_timestamp(dt) == "2026-04-22T143201Z"


# =============================================================================
# build_report_filename
# =============================================================================


def test_filename_formato_canonico() -> None:
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)
	assert (
		build_report_filename("http://127.0.0.1:3000", now=dt)
		== "2026-04-22T143201Z-127-0-0-1-3000.md"
	)


def test_filename_extension_md() -> None:
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)
	assert build_report_filename("x", now=dt).endswith(".md")


def test_filename_ahora_sin_parametro() -> None:
	# Sin `now` no petamos — sólo verificamos que termina en .md y trae el
	# año actual-ish. Este es el único test no-determinista y es a propósito.
	name = build_report_filename("http://127.0.0.1:3000")
	assert name.endswith(".md")
	assert name[:4].isdigit()  # año en los primeros 4 chars


# =============================================================================
# write_report
# =============================================================================


def test_write_report_crea_directorio(tmp_path: Path) -> None:
	reports = tmp_path / "nested" / "reports"  # no existe aún
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)

	path = write_report(
		"# hola\n\ncontenido",
		target="http://127.0.0.1:3000",
		reports_dir=reports,
		now=dt,
	)

	assert reports.is_dir()
	assert path.exists()
	assert path.parent == reports.resolve()
	assert path.name == "2026-04-22T143201Z-127-0-0-1-3000.md"


def test_write_report_contenido_utf8(tmp_path: Path) -> None:
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)
	path = write_report(
		"# Informe\n\nEvidencia con acentos: café, niño, SQL",
		target="localhost:3000",
		reports_dir=tmp_path,
		now=dt,
	)
	content = path.read_text(encoding="utf-8")
	assert "café" in content
	assert "niño" in content


def test_write_report_garantiza_newline_final(tmp_path: Path) -> None:
	# Regresión: sin newline final herramientas POSIX se quejan.
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)
	path = write_report(
		"contenido sin newline",
		target="x",
		reports_dir=tmp_path,
		now=dt,
	)
	assert path.read_text(encoding="utf-8").endswith("\n")


def test_write_report_devuelve_path_absoluto(tmp_path: Path) -> None:
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)
	path = write_report(
		"hola",
		target="x",
		reports_dir=tmp_path,
		now=dt,
	)
	assert path.is_absolute()


def test_write_report_acepta_str_como_reports_dir(tmp_path: Path) -> None:
	# El CLI pasará strings desde Typer — aceptamos str igual que Path.
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)
	path = write_report(
		"hola",
		target="x",
		reports_dir=str(tmp_path),
		now=dt,
	)
	assert path.exists()


def test_write_report_sobreescribe_si_existe(tmp_path: Path) -> None:
	# Documentamos el comportamiento: colisión → overwrite.
	dt = datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc)
	p1 = write_report("v1", target="x", reports_dir=tmp_path, now=dt)
	p2 = write_report("v2", target="x", reports_dir=tmp_path, now=dt)

	assert p1 == p2
	assert p2.read_text(encoding="utf-8").startswith("v2")


def test_build_filename_html_ext():
    from datetime import datetime, timezone

    from nexus.reporting.writer import build_report_filename
    name = build_report_filename("http://127.0.0.1:3000", now=datetime(2026, 6, 22, 1, 2, 3, tzinfo=timezone.utc), ext="html")
    assert name.endswith(".html")
    assert name == "2026-06-22T010203Z-127-0-0-1-3000.html"


def test_build_filename_default_md_unchanged():
    from datetime import datetime, timezone

    from nexus.reporting.writer import build_report_filename
    name = build_report_filename("http://127.0.0.1:3000", now=datetime(2026, 6, 22, 1, 2, 3, tzinfo=timezone.utc))
    assert name.endswith(".md")


def test_write_report_html(tmp_path):
    from nexus.reporting.writer import write_report_html
    p = write_report_html("<html></html>", target="http://127.0.0.1:3000", reports_dir=tmp_path)
    assert p.suffix == ".html"
    assert p.read_text(encoding="utf-8").startswith("<html>")
