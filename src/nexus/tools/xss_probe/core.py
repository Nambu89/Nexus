"""Lógica pura de xss_probe: url + params/body → list[Finding].

Fuzzea automáticamente todos los campos string de `params` (query string) y
`body` (JSON) — un parámetro a la vez. Para cada parámetro inyectable prueba
3 contextos XSS (raw_html, attribute, script) y emite un Finding si el marcador
inyectado se refleja sin escapar (high) o escapado (info).

USO SÓLO EN LAB AISLADO (127.0.0.1).
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

from nexus.models.finding import Finding, Severity
from nexus.tools.xss_probe.payloads import XSS_CONTEXTS, new_marker, render_payload
from nexus.tools.xss_probe.rules import ResponseSnapshot, classify_reflection

DEFAULT_TIMEOUT = 30.0
MAX_BODY_BYTES = 64 * 1024  # 64 KB

_OWASP = ["A03:2021"]
_REMEDIATION = (
    "Aplicar output encoding contextual (HTML/attr/JS) sobre todo input "
    "reflejado y una Content-Security-Policy restrictiva."
)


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
    funcionen sin abrir sockets.

    El snapshot vacío mantiene el contrato de las rules (no hace falta que
    ellas distingan error de red de response real).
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


def _finding(
    target: str,
    point: InjectionPoint,
    context: str,
    payload: str,
    severity: Severity,
    body_sample: str,
) -> Finding:
    return Finding(
        tool="xss_probe",
        category="web",
        severity=severity,
        title=f"XSS reflejado ({context}) en parámetro '{point.name}'",
        description=(
            f"El parámetro '{point.name}' ({point.location}) de {target} refleja "
            f"un marcador inyectado en contexto {context} "
            + (
                "sin escapar (explotable)."
                if severity == "high"
                else "pero escapado (informativo)."
            )
        ),
        target=target,
        evidence=f"Payload: {payload}\nContexto: {context}\nSnippet: {body_sample[:300]}",
        remediation=_REMEDIATION,
        owasp_ref=_OWASP,
        raw_output={
            "context": context,
            "param": point.name,
            "location": point.location,
            "payload": payload,
            "escaped": severity != "high",
        },
    )


# =============================================================================
# Probe per injection point
# =============================================================================


def _probe_point(
    client: httpx.Client,
    *,
    method: str,
    base_url: str,
    query_points: list[InjectionPoint],
    body: dict[str, Any] | None,
    point: InjectionPoint,
    target: str,
) -> list[Finding]:
    """Inyecta el marcador en 3 contextos; emite un Finding con el peor veredicto."""
    marker = new_marker()
    worst: tuple[str, str, str] | None = None  # (context, payload, body_sample)
    for context, template in XSS_CONTEXTS:
        payload = render_payload(template, marker)
        new_url, new_body = _build_request_args(
            base_url=base_url,
            query_points=query_points,
            body=body,
            inject=point,
            payload=payload,
        )
        resp = _send(client, method=method, url=new_url, body=new_body)
        verdict = classify_reflection(resp.body, payload)
        if verdict == "unescaped":
            return [_finding(target, point, context, payload, "high", resp.body)]
        if verdict == "escaped" and worst is None:
            worst = (context, payload, resp.body)
    if worst is not None:
        context, payload, body_sample = worst
        return [_finding(target, point, context, payload, "info", body_sample)]
    return []


# =============================================================================
# Función principal
# =============================================================================


def probe(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    client: httpx.Client | None = None,
) -> list[Finding]:
    """Fuzzea XSS reflejado contra `url` y devuelve findings.

    Args:
        url: URL del target. Si trae query string, sus params se fuzzean.
        method: "GET" | "POST" (case-insensitive).
        body: dict JSON. Sus campos string top-level se fuzzean. None = sin body.
        timeout: timeout httpx por request.
        client: opcional; útil en tests para inyectar `MockTransport`.

    Returns:
        Lista de `Finding`. Puede estar vacía si el target no es vulnerable.
    """
    method = method.upper()
    base_url, query_points = _extract_query_points(url)
    body_points = _extract_body_points(body)
    all_points = query_points + body_points

    target_canonical = url

    findings: list[Finding] = []

    owns_client = client is None
    if client is None:
        client = httpx.Client(timeout=timeout, follow_redirects=True, verify=False)

    try:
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
                )
            )
    finally:
        if owns_client:
            client.close()  # type: ignore[union-attr]

    return findings
