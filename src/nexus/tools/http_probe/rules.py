"""Reglas deterministas para el parseo de respuestas HTTP.

Tres familias de reglas:
- `check_missing_security_headers`: falta de CSP/X-Frame-Options/etc. → low.
  HSTS en HTTPS ausente → medium (riesgo mayor: SSL stripping).
- `check_server_disclosure`: Server con versión, X-Powered-By → low.
- `detect_tech_stack`: fingerprints vía cookies/headers/meta generator → info.

Ninguna regla mira al LLM ni a la DB. Sólo dict + regex.
"""

from __future__ import annotations

import re

from nexus.models.finding import Finding


def _get_header(headers: dict[str, str], name: str) -> str | None:
	"""Devuelve el valor de un header case-insensitive, o None si falta."""
	name_lower = name.lower()
	for k, v in headers.items():
		if k.lower() == name_lower:
			return v
	return None


# =============================================================================
# Headers de seguridad faltantes
# =============================================================================

# header -> (severity, title, razón legible)
_SECURITY_HEADERS: dict[str, tuple[str, str, str]] = {
	"Content-Security-Policy": (
		"low",
		"Falta Content-Security-Policy",
		"Limita qué recursos puede cargar el navegador — defensa clave contra XSS.",
	),
	"X-Frame-Options": (
		"low",
		"Falta X-Frame-Options",
		"Protege contra clickjacking. Alternativa equivalente: CSP frame-ancestors.",
	),
	"X-Content-Type-Options": (
		"low",
		"Falta X-Content-Type-Options",
		"Evita MIME sniffing. Valor recomendado: 'nosniff'.",
	),
	"Referrer-Policy": (
		"low",
		"Falta Referrer-Policy",
		"Controla qué se envía en el Referer a sitios externos.",
	),
}


def check_missing_security_headers(
	url: str, headers: dict[str, str]
) -> list[Finding]:
	"""Genera un finding por cada header de seguridad ausente."""
	findings: list[Finding] = []
	for header, (severity, title, reason) in _SECURITY_HEADERS.items():
		if _get_header(headers, header) is None:
			findings.append(
				Finding(
					tool="http_probe",
					category="web",
					severity=severity,  # type: ignore[arg-type]
					title=title,
					description=(
						f"{url} no devuelve el header '{header}'. {reason}"
					),
					target=url,
					evidence=f"Header '{header}' ausente en la respuesta.",
					remediation=f"Añadir '{header}' a la respuesta del servidor.",
					owasp_ref=["A05:2021"],  # Security Misconfiguration
				)
			)

	# HSTS sólo tiene sentido evaluarlo si la URL es HTTPS.
	if url.lower().startswith("https://") and _get_header(
		headers, "Strict-Transport-Security"
	) is None:
		findings.append(
			Finding(
				tool="http_probe",
				category="web",
				severity="medium",
				title="Falta Strict-Transport-Security (HSTS)",
				description=(
					f"El target HTTPS {url} no devuelve HSTS. Sin HSTS, el "
					"navegador puede ser degradado a HTTP (SSL stripping)."
				),
				target=url,
				evidence="Header 'Strict-Transport-Security' ausente.",
				remediation=(
					"Añadir 'Strict-Transport-Security: max-age=31536000; "
					"includeSubDomains'."
				),
				owasp_ref=["A05:2021"],
			)
		)

	return findings


# =============================================================================
# Information disclosure (Server / X-Powered-By)
# =============================================================================

# Cualquier formato "N.N" o "N.N.N" en el header delata versión.
_VERSIONED_RE = re.compile(r"\d+\.\d+(?:\.\d+)?")


def check_server_disclosure(
	url: str, headers: dict[str, str]
) -> list[Finding]:
	"""Detecta info disclosure en headers Server / X-Powered-By."""
	findings: list[Finding] = []

	server = _get_header(headers, "Server")
	if server and _VERSIONED_RE.search(server):
		findings.append(
			Finding(
				tool="http_probe",
				category="web",
				severity="low",
				title="Server header expone versión",
				description=(
					f"{url} expone la versión del servidor en el header "
					"'Server'. Facilita a un atacante mapear CVEs conocidos."
				),
				target=url,
				evidence=f"Server: {server}",
				remediation=(
					"Ocultar la versión (p. ej. `ServerTokens Prod` en Apache, "
					"`server_tokens off;` en nginx)."
				),
				owasp_ref=["A05:2021"],
			)
		)

	powered_by = _get_header(headers, "X-Powered-By")
	if powered_by:
		findings.append(
			Finding(
				tool="http_probe",
				category="web",
				severity="low",
				title="Header X-Powered-By expone tecnología",
				description=(
					f"{url} devuelve X-Powered-By revelando el stack interno."
				),
				target=url,
				evidence=f"X-Powered-By: {powered_by}",
				remediation=(
					"Suprimir el header (p. ej. `app.disable('x-powered-by')` "
					"en Express; eliminarlo del php.ini en PHP)."
				),
				owasp_ref=["A05:2021"],
			)
		)

	return findings


# =============================================================================
# Tech stack detection
# =============================================================================

# cookie_name_lower -> tech legible
_COOKIE_FINGERPRINTS: dict[str, str] = {
	"phpsessid": "PHP",
	"jsessionid": "Java Servlet (JSP/Spring/Tomcat)",
	"connect.sid": "Express / connect.js (Node)",
	"asp.net_sessionid": "ASP.NET",
	"laravel_session": "Laravel (PHP)",
	"ci_session": "CodeIgniter (PHP)",
	"cakephp": "CakePHP",
	"_rails_session": "Ruby on Rails",
	"django_session": "Django",
	"xsrf-token": "Angular / Laravel",
}

_META_GENERATOR_RE = re.compile(
	r'<meta\s+name=["\']generator["\']\s+content=["\']([^"\']+)["\']',
	re.IGNORECASE,
)


def detect_tech_stack(
	url: str,
	headers: dict[str, str],
	cookies: dict[str, str],
	body: str,
) -> list[Finding]:
	"""Detecta tecnologías del target vía fingerprints de cookies/headers/body."""
	# Usamos dict para deduplicar: misma tech desde varias fuentes → una entrada.
	detected: dict[str, str] = {}

	# Cookies
	for cookie_name in cookies:
		key = cookie_name.lower()
		if key in _COOKIE_FINGERPRINTS:
			tech = _COOKIE_FINGERPRINTS[key]
			detected.setdefault(tech, f"Cookie: {cookie_name}")

	# Headers (X-Powered-By y Server)
	powered_by = _get_header(headers, "X-Powered-By")
	if powered_by:
		detected.setdefault(powered_by, f"X-Powered-By: {powered_by}")

	server = _get_header(headers, "Server")
	if server:
		detected.setdefault(server, f"Server: {server}")

	# Body: <meta name="generator" content="...">
	m = _META_GENERATOR_RE.search(body or "")
	if m:
		generator = m.group(1)
		detected.setdefault(generator, f"<meta generator>: {generator}")

	return [
		Finding(
			tool="http_probe",
			category="web",
			severity="info",
			title=f"Tech detectada: {tech}",
			description=(
				f"En {url} se detectó el stack/tecnología '{tech}'. "
				"Útil para seleccionar los siguientes tests específicos."
			),
			target=url,
			evidence=evidence,
		)
		for tech, evidence in detected.items()
	]
