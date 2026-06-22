"""Lógica pura de sqli_probe: url + params/body → list[Finding].

Fuzzea automáticamente todos los campos string de `params` (query string) y
`body` (JSON) — un parámetro a la vez, resto con valor baseline. Para cada
parámetro inyectable genera hasta 3 findings (error / boolean / time) según
la técnica que haya matcheado.

USO SÓLO EN LAB AISLADO (127.0.0.1).

Decisiones:
- `httpx.Client` síncrono. Cada probe hace O(N) requests (N = params × payloads),
  el async no aporta aquí para un MVP contra 127.0.0.1.
- `verify=False` + `follow_redirects=True` por coherencia con http_probe.
- El body se trunca a 64 KB para las regex de error-based — protege RAM.
- Inyectamos un parámetro a la vez. Los demás se envían con su valor baseline
  original para minimizar el ruido diferencial.
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

from nexus.models.finding import Finding
from nexus.tools.sqli_probe.payloads import (
	BOOLEAN_PAIRS,
	ERROR_PAYLOADS,
	TIME_PAYLOADS,
	render_time_payload,
)
from nexus.tools.sqli_probe.rules import (
	ResponseSnapshot,
	detect_boolean_based,
	detect_error_based,
	detect_time_based,
)

DEFAULT_TIMEOUT = 30.0
MAX_BODY_BYTES = 64 * 1024  # 64 KB — igual que http_probe


# =============================================================================
# Helpers de introspección: qué parámetros podemos inyectar
# =============================================================================


@dataclass(frozen=True)
class InjectionPoint:
	"""Un punto concreto donde inyectar.

	`location` identifica dónde vive el parámetro en la request:
	- "query": query string de la URL.
	- "body": campo del body JSON.

	`name` es la clave (ej. "email"). `baseline_value` es el valor original
	que el usuario pasó — lo usamos como referencia para medir diferencias.
	"""

	location: str  # "query" | "body"
	name: str
	baseline_value: str


def _extract_query_points(url: str) -> tuple[str, list[InjectionPoint]]:
	"""Saca los params de query de la URL. Devuelve (url_sin_query, points).

	`parse_qsl` preserva orden y keys repetidas. Si el usuario pasa ?a=1&a=2
	generamos 2 InjectionPoint con el mismo name — poco común pero soportado.
	"""
	parsed = urlparse(url)
	pairs = parse_qsl(parsed.query, keep_blank_values=True)
	points = [
		InjectionPoint(location="query", name=k, baseline_value=v)
		for k, v in pairs
	]
	stripped = urlunparse(parsed._replace(query=""))
	return stripped, points


def _extract_body_points(body: dict[str, Any] | None) -> list[InjectionPoint]:
	"""Saca los campos string del body JSON. Ignora ints, listas, dicts anidados.

	Decisión consciente: para MVP sólo fuzzeamos campos string top-level.
	Bodies anidados (p. ej. JSON APIs con objetos complejos) se pueden
	añadir en una v2 con recursión.
	"""
	if not body:
		return []
	return [
		InjectionPoint(location="body", name=k, baseline_value=v)
		for k, v in body.items()
		if isinstance(v, str)
	]


# =============================================================================
# Request helpers: construir y enviar la petición con un parámetro inyectado
# =============================================================================


def _build_request_args(
	*,
	base_url: str,
	query_points: list[InjectionPoint],
	body: dict[str, Any] | None,
	inject: InjectionPoint,
	payload: str,
) -> tuple[str, dict[str, Any] | None]:
	"""Construye (url_final, body_final) con `inject.name` sustituido por `payload`.

	Devolvemos tupla para que el caller llame a `client.request()` sin tener
	que saber si el parámetro estaba en query o en body.
	"""
	# Query: reconstruimos url con los params, sustituyendo el inyectado.
	new_query_pairs: list[tuple[str, str]] = []
	for qp in query_points:
		if inject.location == "query" and qp.name == inject.name:
			new_query_pairs.append((qp.name, payload))
		else:
			new_query_pairs.append((qp.name, qp.baseline_value))

	parsed = urlparse(base_url)
	new_url = urlunparse(parsed._replace(query=urlencode(new_query_pairs)))

	# Body: deepcopy para no mutar el dict del caller.
	new_body: dict[str, Any] | None = None
	if body is not None:
		new_body = copy.deepcopy(body)
		if inject.location == "body":
			new_body[inject.name] = payload

	return new_url, new_body


def _send(
	client: httpx.Client,
	*,
	method: str,
	url: str,
	body: dict[str, Any] | None,
) -> ResponseSnapshot:
	"""Envía la request y devuelve un ResponseSnapshot. Errores de red → snapshot "vacío".

	Medimos el elapsed con `time.perf_counter()` en lugar de `response.elapsed`
	porque httpx sólo setea `.elapsed` cuando la respuesta pasa por un socket
	real — con `MockTransport` no existe el atributo, y queremos que los tests
	funcionen sin abrir sockets. Como bonus, `perf_counter()` mide lo que nos
	interesa de verdad (tiempo visto por el cliente) sin depender de internals.

	El snapshot vacío mantiene el contrato de las rules (no hace falta que
	ellas distingan error de red de response real). Como baseline con status
	0 y length 0 las heurísticas no matchearán.
	"""
	start = time.perf_counter()
	try:
		if body is not None:
			response = client.request(method, url, json=body)
		else:
			response = client.request(method, url)
	except httpx.HTTPError:
		elapsed = time.perf_counter() - start
		return ResponseSnapshot(status=0, length=0, elapsed_seconds=elapsed, body="")

	elapsed = time.perf_counter() - start
	body_text = (response.text or "")[:MAX_BODY_BYTES]
	return ResponseSnapshot(
		status=response.status_code,
		length=len(response.content or b""),
		elapsed_seconds=elapsed,
		body=body_text,
	)


# =============================================================================
# Builders de Findings
# =============================================================================


_OWASP_SQLI = ["A03:2021"]  # Injection
_REMEDIATION = (
	"Usar prepared statements o queries parametrizadas. Nunca concatenar "
	"input del usuario a SQL. Aplicar input validation (allow-list) y "
	"principio de mínimo privilegio al usuario de DB."
)


def _finding_error_based(
	target: str, point: InjectionPoint, payload: str, pattern: str, body_sample: str
) -> Finding:
	return Finding(
		tool="sqli_probe",
		category="web",
		severity="medium",
		title=f"Posible SQL Injection error-based en parámetro '{point.name}'",
		description=(
			f"El parámetro '{point.name}' ({point.location}) del target {target} "
			"devuelve un error de motor de DB al enviar una comilla. Puede "
			"indicar concatenación directa de input en la query SQL, aunque "
			"también podría ser sólo manejo pobre de excepciones."
		),
		target=target,
		evidence=(
			f"Payload: {payload}\nPatrón de error detectado: {pattern}\n"
			f"Body snippet: {body_sample[:500]}"
		),
		remediation=_REMEDIATION,
		owasp_ref=_OWASP_SQLI,
		raw_output={
			"technique": "error-based",
			"param": point.name,
			"location": point.location,
			"payload": payload,
			"matched_pattern": pattern,
		},
	)


def _finding_boolean_based(
	target: str,
	point: InjectionPoint,
	true_payload: str,
	false_payload: str,
	baseline_len: int,
	true_len: int,
	false_len: int,
) -> Finding:
	return Finding(
		tool="sqli_probe",
		category="web",
		severity="high",
		title=f"SQL Injection boolean-based en parámetro '{point.name}'",
		description=(
			f"El parámetro '{point.name}' ({point.location}) del target {target} "
			"responde de forma distinta a un par de payloads lógicamente "
			"opuestos (TRUE vs FALSE), indicando que la DB evalúa la condición "
			"inyectada. Inyección confirmada sin necesidad de ver errores."
		),
		target=target,
		evidence=(
			f"Payload TRUE:  {true_payload}  → length={true_len}\n"
			f"Payload FALSE: {false_payload} → length={false_len}\n"
			f"Baseline:      length={baseline_len}"
		),
		remediation=_REMEDIATION,
		owasp_ref=_OWASP_SQLI,
		raw_output={
			"technique": "boolean-based",
			"param": point.name,
			"location": point.location,
			"payload_true": true_payload,
			"payload_false": false_payload,
			"baseline_length": baseline_len,
			"true_length": true_len,
			"false_length": false_len,
		},
	)


def _finding_time_based(
	target: str,
	point: InjectionPoint,
	payload: str,
	baseline_elapsed: float,
	timed_elapsed: float,
	threshold: float,
) -> Finding:
	return Finding(
		tool="sqli_probe",
		category="web",
		severity="high",
		title=f"SQL Injection time-based en parámetro '{point.name}'",
		description=(
			f"El parámetro '{point.name}' ({point.location}) del target {target} "
			"induce un delay proporcional al SLEEP pedido, confirmando que la "
			"DB ejecuta el payload inyectado. Técnica útil contra blind SQLi "
			"donde no hay diferencia visible en el body."
		),
		target=target,
		evidence=(
			f"Payload: {payload}\n"
			f"Baseline elapsed: {baseline_elapsed:.2f}s\n"
			f"Payload elapsed:  {timed_elapsed:.2f}s (threshold={threshold}s)"
		),
		remediation=_REMEDIATION,
		owasp_ref=_OWASP_SQLI,
		raw_output={
			"technique": "time-based",
			"param": point.name,
			"location": point.location,
			"payload": payload,
			"baseline_elapsed": baseline_elapsed,
			"timed_elapsed": timed_elapsed,
			"threshold": threshold,
		},
	)


# =============================================================================
# Función principal
# =============================================================================


def probe(
	url: str,
	*,
	method: str = "GET",
	body: dict[str, Any] | None = None,
	time_threshold: float = 4.0,
	sleep_duration: int = 5,
	timeout: float = DEFAULT_TIMEOUT,
	client: httpx.Client | None = None,
) -> list[Finding]:
	"""Fuzzea SQLi contra `url` y devuelve findings.

	Args:
		url: URL del target. Si trae query string, sus params se fuzzean.
		method: "GET" | "POST" (case-insensitive).
		body: dict JSON. Sus campos string top-level se fuzzean. None = sin body.
		time_threshold: segundos para considerar un SLEEP como exitoso.
		sleep_duration: valor N usado en `SLEEP(N)`/`pg_sleep(N)`/`WAITFOR DELAY`.
			Debe ser < time_threshold para que no falle por timeout natural.
		timeout: timeout httpx por request. Debe ser > time_threshold + margen.
		client: opcional; útil en tests para inyectar `MockTransport`.

	Returns:
		Lista de `Finding`. Puede estar vacía si el target no es vulnerable.
	"""
	method = method.upper()
	base_url, query_points = _extract_query_points(url)
	body_points = _extract_body_points(body)
	all_points = query_points + body_points

	target_canonical = url  # Finding.__post_init__ normaliza

	findings: list[Finding] = []

	owns_client = client is None
	if owns_client:
		client = httpx.Client(
			timeout=timeout, follow_redirects=True, verify=False
		)

	try:
		# Baseline: request tal cual, sin inyectar — la usamos para comparar.
		baseline_url, baseline_body = _build_request_args(
			base_url=base_url,
			query_points=query_points,
			body=body,
			# Truco: inject con name imposible → no sustituye nada.
			inject=InjectionPoint(location="query", name="__NEVER_MATCH__", baseline_value=""),
			payload="",
		)
		baseline = _send(client, method=method, url=baseline_url, body=baseline_body)

		# Si no hay puntos de inyección, devolvemos lista vacía — el caller
		# (tool.py) podrá añadir metadata en el JSON.
		for point in all_points:
			findings.extend(
				_probe_point(
					client,
					method=method,
					base_url=base_url,
					query_points=query_points,
					body=body,
					point=point,
					target=target_canonical,
					baseline=baseline,
					time_threshold=time_threshold,
					sleep_duration=sleep_duration,
				)
			)
	finally:
		if owns_client:
			client.close()

	return findings


def _probe_point(
	client: httpx.Client,
	*,
	method: str,
	base_url: str,
	query_points: list[InjectionPoint],
	body: dict[str, Any] | None,
	point: InjectionPoint,
	target: str,
	baseline: ResponseSnapshot,
	time_threshold: float,
	sleep_duration: int,
) -> list[Finding]:
	"""Aplica las 3 técnicas a un solo parámetro. Devuelve los findings que disparen."""
	out: list[Finding] = []

	# --- Error-based ---
	# Un único match basta. Iteramos hasta el primer payload que dispare para
	# no spamear findings redundantes sobre el mismo parámetro.
	for payload in ERROR_PAYLOADS:
		new_url, new_body = _build_request_args(
			base_url=base_url,
			query_points=query_points,
			body=body,
			inject=point,
			payload=payload,
		)
		resp = _send(client, method=method, url=new_url, body=new_body)
		pattern = detect_error_based(resp)
		if pattern:
			out.append(
				_finding_error_based(target, point, payload, pattern, resp.body)
			)
			break

	# --- Boolean-based ---
	# Probamos el primer par que dispare. Idem, un finding por parámetro.
	for true_payload, false_payload in BOOLEAN_PAIRS:
		true_url, true_body = _build_request_args(
			base_url=base_url,
			query_points=query_points,
			body=body,
			inject=point,
			payload=true_payload,
		)
		false_url, false_body = _build_request_args(
			base_url=base_url,
			query_points=query_points,
			body=body,
			inject=point,
			payload=false_payload,
		)
		true_resp = _send(client, method=method, url=true_url, body=true_body)
		false_resp = _send(client, method=method, url=false_url, body=false_body)
		if detect_boolean_based(baseline, true_resp, false_resp):
			out.append(
				_finding_boolean_based(
					target,
					point,
					true_payload,
					false_payload,
					baseline.length,
					true_resp.length,
					false_resp.length,
				)
			)
			break

	# --- Time-based ---
	# Sólo tiene sentido si el baseline es rápido. Probamos un payload por
	# motor hasta encontrar uno que induzca delay.
	if baseline.elapsed_seconds < 1.0:
		for template in TIME_PAYLOADS:
			payload = render_time_payload(template, sleep_duration)
			new_url, new_body = _build_request_args(
				base_url=base_url,
				query_points=query_points,
				body=body,
				inject=point,
				payload=payload,
			)
			resp = _send(client, method=method, url=new_url, body=new_body)
			if detect_time_based(baseline, resp, threshold_seconds=time_threshold):
				out.append(
					_finding_time_based(
						target,
						point,
						payload,
						baseline.elapsed_seconds,
						resp.elapsed_seconds,
						time_threshold,
					)
				)
				break

	return out
