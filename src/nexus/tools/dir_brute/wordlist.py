"""Wordlist embebida para dir_brute.

Decisiones:
- Embebida (no fichero externo) para que la tool funcione sin dependencias.
- ~100 paths, suficientes para lab educativo sin convertir esto en un gobuster.
- Paths SIN '/' al inicio — se concatenan con urljoin sobre base_url acabado en '/'.
- Agrupados por categoría para que leer el fichero sea rápido y modificable.
"""

from __future__ import annotations

DEFAULT_WORDLIST: tuple[str, ...] = (
	# ------------------------------------------------------------------
	# Exposición de sistemas de control de versiones
	# ------------------------------------------------------------------
	".git/HEAD",
	".git/config",
	".git/index",
	".svn/entries",
	".hg/store/00manifest.i",
	".bzr/README",
	# ------------------------------------------------------------------
	# Ficheros de entorno y configuración
	# ------------------------------------------------------------------
	".env",
	".env.local",
	".env.production",
	".env.development",
	"config.php",
	"config.php.bak",
	"configuration.php",
	"web.config",
	"web.config.bak",
	"wp-config.php",
	"wp-config.php.bak",
	"settings.py",
	# ------------------------------------------------------------------
	# Backups y dumps de DB
	# ------------------------------------------------------------------
	"backup.sql",
	"backup.zip",
	"backup.tar.gz",
	"dump.sql",
	"database.sql",
	"db.sql",
	"db.sqlite",
	"db.sqlite3",
	"site.tar.gz",
	".DS_Store",
	# ------------------------------------------------------------------
	# Paneles de administración
	# ------------------------------------------------------------------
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
	"adminer.php",
	# ------------------------------------------------------------------
	# API y documentación
	# ------------------------------------------------------------------
	"api",
	"api/v1",
	"api/v2",
	"swagger",
	"swagger-ui",
	"swagger-ui.html",
	"swagger.json",
	"openapi.json",
	"docs",
	"redoc",
	"graphql",
	"graphiql",
	"actuator",
	"actuator/env",
	"actuator/health",
	# ------------------------------------------------------------------
	# Information disclosure
	# ------------------------------------------------------------------
	"robots.txt",
	"sitemap.xml",
	"humans.txt",
	"server-status",
	"server-info",
	"info.php",
	"phpinfo.php",
	"test.php",
	"health",
	"healthz",
	"metrics",
	"status",
	# ------------------------------------------------------------------
	# Auth
	# ------------------------------------------------------------------
	"login",
	"signin",
	"register",
	"signup",
	"auth",
	"logout",
	# ------------------------------------------------------------------
	# Upload endpoints
	# ------------------------------------------------------------------
	"upload",
	"uploads",
	"files",
	"media",
	# ------------------------------------------------------------------
	# Dev / test / staging / backups genéricos
	# ------------------------------------------------------------------
	"test",
	"tests",
	"debug",
	"dev",
	"staging",
	"old",
	"bak",
	"backup",
	"backups",
	"tmp",
	"temp",
	# ------------------------------------------------------------------
	# Web shells comunes (firma de post-exploit)
	# ------------------------------------------------------------------
	"shell.php",
	"cmd.php",
	"c99.php",
	"r57.php",
	"webshell.php",
	# ------------------------------------------------------------------
	# Misc
	# ------------------------------------------------------------------
	"portal",
	"dashboard",
	"install",
	"install.php",
	"setup",
	"setup.php",
	".htaccess",
	".htpasswd",
	"README",
	"README.md",
)
