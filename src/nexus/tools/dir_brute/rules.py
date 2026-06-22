"""Reglas de clasificación para paths descubiertos por dir_brute.

Lógica `classify(path, status)`:
- Sólo nos interesan códigos 200, 301/302/307, 401, 403.
- 200 en path del set "high-risk" (.env, .git/*, dumps, shells, wp-config, ...)
  → severity='critical'.
- 200 en path del set "medium-risk" (admin, phpmyadmin, server-status, ...)
  → severity='high'.
- 200 en cualquier otro path → severity='info' (existe).
- 401/403 en path sensible → severity='low' (existe pero protegido).
- 401/403 en path no sensible → severity='info'.
- 301/302/307 → severity='info' (redirect).
- Resto (404, 5xx, ...) → None (no generamos finding).

Mantener los sets aquí como fuente de verdad — son los mismos que usa el test.
"""

from __future__ import annotations

from typing import Literal

Severity = Literal["critical", "high", "medium", "low", "info"]


# Si responde 200 → critical (info filtrada directamente)
_HIGH_RISK_IF_OPEN: frozenset[str] = frozenset({
	".env",
	".env.local",
	".env.production",
	".env.development",
	".git/HEAD",
	".git/config",
	".git/index",
	".svn/entries",
	".hg/store/00manifest.i",
	".bzr/README",
	"wp-config.php",
	"wp-config.php.bak",
	"config.php.bak",
	"web.config.bak",
	"configuration.php",
	"backup.sql",
	"backup.zip",
	"backup.tar.gz",
	"dump.sql",
	"database.sql",
	"db.sql",
	"db.sqlite",
	"db.sqlite3",
	"site.tar.gz",
	".htpasswd",
	"shell.php",
	"cmd.php",
	"c99.php",
	"r57.php",
	"webshell.php",
	"adminer.php",
	"phpinfo.php",
	"info.php",
	"actuator/env",
})

# Si responde 200 → high (panel sensible accesible)
_MEDIUM_RISK_IF_OPEN: frozenset[str] = frozenset({
	"admin",
	"admin/",
	"admin/login",
	"administrator",
	"administrator/",
	"wp-admin",
	"wp-admin/",
	"wp-login.php",
	"manager",
	"manager/html",
	"console",
	"phpmyadmin",
	"phpmyadmin/",
	"pma",
	"server-status",
	"server-info",
	"install",
	"install.php",
	"setup",
	"setup.php",
	".DS_Store",
	"actuator",
	"actuator/health",
})

_INTERESTING_STATUSES: frozenset[int] = frozenset({200, 301, 302, 307, 401, 403})


def classify(path: str, status: int) -> tuple[Severity, str] | None:
	"""Devuelve (severity, title) si el par es interesante, o None."""
	if status not in _INTERESTING_STATUSES:
		return None

	if status == 200:
		if path in _HIGH_RISK_IF_OPEN:
			return ("critical", f"Archivo sensible expuesto: /{path}")
		if path in _MEDIUM_RISK_IF_OPEN:
			return ("high", f"Panel/endpoint sensible accesible: /{path}")
		return ("info", f"Endpoint accesible: /{path}")

	if status in (401, 403):
		if path in _HIGH_RISK_IF_OPEN or path in _MEDIUM_RISK_IF_OPEN:
			return (
				"low",
				f"Endpoint sensible existe pero protegido: /{path} ({status})",
			)
		return ("info", f"Endpoint restringido: /{path} ({status})")

	# 301 / 302 / 307
	return ("info", f"Endpoint redirige: /{path} ({status})")
