"""Writer de reportes de pentest a disco.

Guarda el markdown producido por ReportAgent en `./reports/<nombre>.md` con
un nombre de archivo que:

1. Es Windows-safe (sin `:`, `/`, `?`, `*`, `<`, `>`, `|`, `"`). Es crítico
   porque el timestamp ISO por defecto lleva `:` y Windows lo rechaza.
2. Se ordena cronológicamente de forma natural (timestamp primero).
3. Incluye el target slugificado para poder distinguir varios pentests del
   mismo día contra hosts distintos.

Formato final: `2026-04-22T143201Z-127-0-0-1-3000.md`

El módulo es puro (sin dependencias de Rich, no toca la red ni la DB) —
`write_report` sólo escribe a disco.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

# =============================================================================
# Helpers puros (testables sin I/O)
# =============================================================================

# Caracteres prohibidos en nombres de archivo Windows. No metemos todos (p.ej.
# los control chars < 0x20 no aparecen en URLs sanas) pero sí los que pueden
# salir de un urlparse normal.
_WINDOWS_UNSAFE_RE = re.compile(r'[<>:"/\\|?*]')
# Colapsa cualquier run de caracteres non-alfanuméricos-non-punto a un único
# guion. Deja puntos porque "127.0.0.1" se legibilidad mejor como
# "127-0-0-1" que como "127001" — preferimos el guion.
_SLUG_RE = re.compile(r"[^A-Za-z0-9]+")


def _slug_target(target: str) -> str:
	"""Convierte una URL o host a un slug Windows-safe.

	Ejemplos:
	- "http://127.0.0.1:3000"        → "127-0-0-1-3000"
	- "https://example.com/path?q=1" → "example-com"
	- "localhost:8080"               → "localhost-8080"
	- ""                             → "unknown-target"

	Prioriza el netloc (host:port) sobre el path completo: el path es
	ruidoso y los puertos distinguen targets en el mismo host (que es el
	caso típico en el lab de Nexus).
	"""
	if not target:
		return "unknown-target"

	# CUIDADO con urlparse: sin esquema ("localhost:8080") lo interpreta
	# como scheme="localhost" path="8080" y perdemos el host. Sólo usamos
	# urlparse cuando hay esquema explícito; en el resto vamos raw.
	if "://" in target:
		parsed = urlparse(target)
		netloc = parsed.netloc or parsed.path
	else:
		netloc = target

	# Si netloc sigue teniendo path tras '/' (caso "localhost:8080/foo"),
	# corta ahí — sólo nos interesa host:port.
	netloc = netloc.split("/", 1)[0]

	# Colapsa todo lo non-alfanumérico a guiones y recorta en extremos.
	slug = _SLUG_RE.sub("-", netloc).strip("-").lower()
	return slug or "unknown-target"


def _format_timestamp(dt: datetime) -> str:
	"""Serializa un datetime a string compacto y Windows-safe.

	`datetime.isoformat()` mete `:` que Windows prohibe en nombres de
	archivo. Reemplazamos por nada para compactarlo y añadimos 'Z' si el
	datetime es UTC (lo habitual en este módulo).

	Ejemplo: 2026-04-22 14:32:01 UTC → "2026-04-22T143201Z".
	"""
	# Convertimos a UTC si viene con tzinfo distinta; si es naive asumimos UTC
	# silenciosamente (el llamador no lo debería hacer, pero no petamos).
	if dt.tzinfo is not None:
		dt = dt.astimezone(timezone.utc)

	base = dt.strftime("%Y-%m-%dT%H%M%S")
	return f"{base}Z"


def build_report_filename(
	target: str,
	*,
	now: datetime | None = None,
	ext: str = "md",
) -> str:
	"""Construye el nombre de archivo (sin carpeta) para un reporte.

	Args:
		target: URL o host del target — se slugifica.
		now: si se pasa, se usa como timestamp (útil en tests para
			determinismo). Si None, se usa `datetime.now(timezone.utc)`.
		ext: extensión del archivo sin punto (default "md"; usa "html" para HTML).

	Returns:
		Nombre de archivo con la extensión indicada, sin partes de path.

	Ejemplo:
		>>> build_report_filename("http://127.0.0.1:3000",
		...                       now=datetime(2026, 4, 22, 14, 32, 1, tzinfo=timezone.utc))
		'2026-04-22T143201Z-127-0-0-1-3000.md'
	"""
	if now is None:
		now = datetime.now(timezone.utc)
	ts = _format_timestamp(now)
	slug = _slug_target(target)
	name = f"{ts}-{slug}.{ext}"

	# Paranoia adicional: si por alguna razón queda un caracter prohibido
	# (p.ej. un target exótico que se cuele por el slug), lo saneamos aquí
	# antes de devolver. No debería dispararse nunca — pero barato.
	return _WINDOWS_UNSAFE_RE.sub("-", name)


# =============================================================================
# I/O — write_report
# =============================================================================


def write_report(
	markdown: str,
	*,
	target: str,
	reports_dir: Path | str = Path("./reports"),
	now: datetime | None = None,
) -> Path:
	"""Guarda `markdown` en `reports_dir/<nombre-generado>.md`.

	Args:
		markdown: el cuerpo del reporte, tal cual lo emitió ReportAgent.
			No se modifica (salvo asegurar terminación con newline).
		target: URL/host del target — alimenta el nombre del archivo.
		reports_dir: carpeta destino. Se crea (con parents) si no existe.
			Default `./reports` relativo al cwd del proceso.
		now: timestamp a usar. None → hora actual UTC.

	Returns:
		`Path` absoluto del archivo escrito.

	Notas:
		- Si ya existe un archivo con el mismo nombre (colisión por mismo
		  timestamp y mismo target — improbable porque el timestamp llega
		  al segundo), sobreescribe. No nos complicamos con
		  desambiguación numérica; es un caso límite.
		- Escribe siempre en UTF-8 con newlines de Unix — markdown
		  compatible con cualquier viewer.
	"""
	reports_dir = Path(reports_dir)
	reports_dir.mkdir(parents=True, exist_ok=True)

	filename = build_report_filename(target, now=now)
	path = reports_dir / filename

	# Normalizamos terminación con newline para que herramientas POSIX
	# (`cat`, `tail`, Git) no se quejen del final del archivo.
	body = markdown if markdown.endswith("\n") else markdown + "\n"
	path.write_text(body, encoding="utf-8", newline="\n")

	return path.resolve()


def write_report_html(
	html: str,
	*,
	target: str,
	reports_dir: Path | str = Path("./reports"),
	now: datetime | None = None,
) -> Path:
	"""Guarda `html` en `reports_dir/<nombre>.html` (mismo naming Windows-safe)."""
	reports_dir = Path(reports_dir)
	reports_dir.mkdir(parents=True, exist_ok=True)
	filename = build_report_filename(target, now=now, ext="html")
	path = reports_dir / filename
	body = html if html.endswith("\n") else html + "\n"
	path.write_text(body, encoding="utf-8", newline="\n")
	return path.resolve()
