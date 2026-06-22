"""Core de dir_brute: itera wordlist contra base_url → list[Finding].

Pura: no sabe nada del LLM ni de la DB. Está pensada para tests y scripts.

Decisiones:
- `httpx.Client` síncrono (mismo patrón que http_probe). Para ~100 requests a
  localhost no compensa el coste de async.
- `follow_redirects=False`: queremos ver el status real (302 también es
  señal). Si el target redirige todo a /, con follow=True veríamos 200 en
  todos lados y el classify sería inútil.
- `verify=False`: lab puede tener self-signed. NO usar fuera del lab.
- Un error de red POR path se traga (continue) — no queremos que un único
  timeout mate el barrido entero.
- Siempre añadimos un finding 'info' con el resumen (paths probados, errores,
  hallazgos) — así el LLM siempre tiene algo que reportar.
"""

from __future__ import annotations

import time
from urllib.parse import urljoin

import httpx

from nexus.models.finding import Finding
from nexus.tools.dir_brute.catchall import (
	Signature,
	detect_catchall,
	matches as sig_matches,
)
from nexus.tools.dir_brute.rules import classify
from nexus.tools.dir_brute.wordlist import DEFAULT_WORDLIST

DEFAULT_TIMEOUT = 5.0
DEFAULT_DELAY = 0.0


def brute(
	base_url: str,
	*,
	wordlist: tuple[str, ...] | list[str] | None = None,
	timeout: float = DEFAULT_TIMEOUT,
	delay: float = DEFAULT_DELAY,
) -> list[Finding]:
	"""Itera la wordlist contra base_url y devuelve findings por hits interesantes.

	Args:
		base_url: URL base del target (p. ej. "http://127.0.0.1:3000").
		wordlist: paths a probar. Si None, usa DEFAULT_WORDLIST.
		timeout: timeout por request en segundos.
		delay: pausa (s) entre requests para rate-limit básico (0 = sin pausa).

	Returns:
		Lista de findings. Incluye siempre un finding 'info' de resumen al final.
	"""
	words = tuple(wordlist) if wordlist is not None else DEFAULT_WORDLIST
	# urljoin necesita que la base acabe en '/' para no "comer" el último segmento.
	normalized_base = base_url if base_url.endswith("/") else base_url + "/"

	findings: list[Finding] = []
	checked = 0
	errors = 0

	with httpx.Client(
		timeout=timeout,
		follow_redirects=False,
		verify=False,
	) as client:
		# Detección de catch-all antes del barrido. Si el sitio responde 200 a
		# rutas aleatorias con firma consistente → es una SPA u otro catch-all,
		# y degradaremos los hits 200 que matcheen esa firma.
		catchall_sig: Signature | None = detect_catchall(client, normalized_base)
		if catchall_sig is not None:
			findings.append(
				Finding(
					tool="dir_brute",
					category="web",
					severity="info",
					title=f"Catch-all detectado sobre {normalized_base}",
					description=(
						"El target devuelve HTTP 200 a rutas aleatorias con firma "
						"consistente. Probablemente es una SPA (React/Angular/Vue) "
						"que delega el routing al cliente, o un servidor con "
						"rewrite catch-all. Los hits 200 que matcheen esta firma "
						"se degradarán a severidad 'info' para evitar falsos "
						"positivos."
					),
					target=normalized_base,
					evidence=(
						f"Firma catch-all: status={catchall_sig.status}, "
						f"content_length={catchall_sig.content_length}, "
						f"md5_prefix={catchall_sig.body_md5[:12]}..."
					),
				)
			)

		for path in words:
			url = urljoin(normalized_base, path)
			try:
				response = client.get(url)
			except httpx.HTTPError:
				errors += 1
				continue
			checked += 1
			verdict = classify(path, response.status_code)
			if verdict is None:
				continue
			severity, title = verdict

			# Degradación por catch-all: si hay firma y el response 200 actual
			# matchea, la app está sirviendo su página genérica — no es un hit
			# real, aunque `classify` lo haya calificado como critical/high.
			if (
				catchall_sig is not None
				and response.status_code == 200
				and sig_matches(catchall_sig, Signature.from_response(response))
			):
				severity = "info"
				title = f"200 probablemente catch-all de SPA: /{path}"

			findings.append(
				Finding(
					tool="dir_brute",
					category="web",
					severity=severity,
					title=title,
					description=(
						f"La URL {url} responde con HTTP {response.status_code}. "
						"Revisar si debería ser accesible públicamente."
					),
					target=normalized_base,
					evidence=f"GET {url} -> HTTP {response.status_code}",
					remediation=(
						"Restringir acceso, mover el recurso fuera del docroot "
						"o eliminarlo si es un artefacto de despliegue."
					),
					owasp_ref=["A05:2021"],
					raw_output={
						"path": path,
						"url": url,
						"status": response.status_code,
						"content_length": len(response.content),
					},
				)
			)
			if delay > 0:
				time.sleep(delay)

	# Finding-resumen siempre presente.
	findings.append(
		Finding(
			tool="dir_brute",
			category="web",
			severity="info",
			title=f"dir_brute completado sobre {normalized_base}",
			description=(
				f"Probados {checked}/{len(words)} paths; {errors} errores de red; "
				f"{len(findings)} hallazgos previos."
			),
			target=normalized_base,
			evidence=(
				f"wordlist={len(words)}, checked={checked}, errors={errors}, "
				f"hits={len(findings)}"
			),
		)
	)
	return findings
