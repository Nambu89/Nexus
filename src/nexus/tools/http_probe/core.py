"""Lógica pura de HTTP probe: url → list[Finding].

Hace un único GET al target, captura headers/cookies/body-sample, y aplica las
reglas deterministas de `rules.py`. No sabe nada del LLM ni de la DB.

Decisiones de diseño:
- Usamos `httpx.Client` síncrono (no async). Una sola request corta, el bloqueo
  de event loop es irrelevante aquí. Si en Fase 2 queremos paralelizar probes,
  migraremos a AsyncClient.
- `verify=False` porque los targets del lab pueden tener certs self-signed
  (WebGoat, DVNA). NO replicar esto fuera del lab.
- `follow_redirects=True` para capturar la respuesta final tras un 301/302.
- Truncamos el body a 64 KB antes de analizarlo — un target malicioso o un
  binario gigante no deberían hacernos gastar RAM.
"""

from __future__ import annotations

import httpx

from nexus.models.finding import Finding
from nexus.tools.http_probe.rules import (
	check_missing_security_headers,
	check_server_disclosure,
	detect_tech_stack,
)

DEFAULT_TIMEOUT = 10.0
MAX_BODY_BYTES = 64 * 1024  # 64 KB


def probe(url: str, *, timeout: float = DEFAULT_TIMEOUT) -> list[Finding]:
	"""Realiza GET a la URL y devuelve findings basados en la respuesta.

	Args:
		url: URL completa del target (p. ej. "http://127.0.0.1:3000").
		timeout: timeout total de la request en segundos.

	Returns:
		`list[Finding]`. Incluye siempre un finding informativo con el status
		code, más los findings que disparen las reglas.
	"""
	try:
		with httpx.Client(
			timeout=timeout,
			follow_redirects=True,
			verify=False,
		) as client:
			response = client.get(url)
	except httpx.HTTPError as ex:
		# Error de red: devolvemos UN finding info (no rompemos la cadena).
		return [
			Finding(
				tool="http_probe",
				category="web",
				severity="info",
				title=f"Error HTTP contra {url}",
				description=(
					f"No se pudo completar la petición GET a {url}: {ex}."
				),
				target=url,
				evidence=f"{type(ex).__name__}: {ex}",
			)
		]

	# httpx.Response: headers case-insensitive en dict-like, cookies dict-like.
	headers: dict[str, str] = {k: v for k, v in response.headers.items()}
	cookies: dict[str, str] = {name: response.cookies[name] for name in response.cookies}
	body_sample = (response.text or "")[:MAX_BODY_BYTES]

	findings: list[Finding] = []
	findings.extend(check_missing_security_headers(url, headers))
	findings.extend(check_server_disclosure(url, headers))
	findings.extend(detect_tech_stack(url, headers, cookies, body_sample))

	# Siempre añadimos un finding "info" con el status, como punto de partida.
	findings.append(
		Finding(
			tool="http_probe",
			category="web",
			severity="info",
			title=f"{url} responde HTTP {response.status_code}",
			description=(
				f"GET {url} devolvió status {response.status_code} "
				f"con {len(headers)} headers."
			),
			target=url,
			evidence=f"HTTP {response.status_code}",
			raw_output={
				"status": response.status_code,
				"headers": headers,
				"cookies": cookies,
			},
		)
	)

	return findings
