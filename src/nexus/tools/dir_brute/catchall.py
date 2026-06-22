"""Detección de catch-all en dir_brute.

Problema que resuelve: las Single-Page Apps (React/Angular/Vue servidas por
Node, por ejemplo Juice Shop) responden HTTP 200 a CUALQUIER ruta desconocida
porque delegan el routing al cliente. Sin esta detección, `dir_brute` ve ~100
"archivos sensibles expuestos" que en realidad no existen en el filesystem del
servidor, sólo es la app devolviendo su `index.html` genérico.

Estrategia:
1. Lanzar 2 requests a rutas aleatorias improbables ANTES del barrido real.
2. Si ambas devuelven 200 y tienen la misma firma (status + content_length
   ±10% + md5 del prefijo del body) → es catch-all determinista o con body
   "casi igual" (CSRF token, timestamp, etc.).
3. Durante el barrido, cada hit 200 se compara contra la firma catch-all; si
   matchea, se degrada a severity 'info'.

Módulo puro — no imprime, no persiste. `core.py` lo consume y decide qué
hacer con el resultado.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from urllib.parse import urljoin

import httpx


# Tamaño del prefijo del body que hashear. 2 KiB cubre el <head> de un HTML
# típico (metas, scripts, CSRF token) sin traer en memoria binarios enormes.
BODY_HASH_PREFIX = 2048

# Tolerancia relativa en content_length para considerar "misma firma" — cubre
# catch-alls con contenido dinámico (nonce, timestamps) pero layout idéntico.
CONTENT_LENGTH_TOLERANCE = 0.10  # 10 %

# Nº de probes aleatorios en `detect_catchall`. 2 permite comparar entre sí sin
# depender de una firma fija; 3+ da robustez marginal a cambio de latencia.
NUM_PROBES = 2


@dataclass(frozen=True)
class Signature:
	"""Firma comparable de un response HTTP.

	Attributes:
		status: código HTTP.
		content_length: `len(response.content)` en bytes.
		body_md5: md5 de los primeros `BODY_HASH_PREFIX` bytes del body.
	"""

	status: int
	content_length: int
	body_md5: str

	@classmethod
	def from_response(cls, response: httpx.Response) -> Signature:
		"""Construye una Signature desde un `httpx.Response` ya resuelto."""
		body = response.content[:BODY_HASH_PREFIX]
		return cls(
			status=response.status_code,
			content_length=len(response.content),
			body_md5=hashlib.md5(body).hexdigest(),  # noqa: S324 (no crypto use)
		)


def matches(a: Signature, b: Signature) -> bool:
	"""True si dos firmas pueden considerarse "el mismo recurso" (catch-all).

	Lógica:
	- Status distinto → False.
	- Mismo md5 → True trivial (body idéntico).
	- Mismo status pero md5 distinto → True sólo si `content_length` difiere
	  como máximo `CONTENT_LENGTH_TOLERANCE` (10 %) en términos relativos. Si
	  alguno tiene content_length 0, exigimos que sean iguales.
	"""
	if a.status != b.status:
		return False
	if a.body_md5 == b.body_md5:
		return True
	if a.content_length == 0 or b.content_length == 0:
		return a.content_length == b.content_length
	diff = abs(a.content_length - b.content_length)
	max_len = max(a.content_length, b.content_length)
	return (diff / max_len) <= CONTENT_LENGTH_TOLERANCE


def _random_probe_path() -> str:
	"""Path improbable: `__nexus_probe_<16 hex>__`."""
	return f"__nexus_probe_{secrets.token_hex(8)}__"


def detect_catchall(
	client: httpx.Client,
	normalized_base: str,
) -> Signature | None:
	"""Intenta detectar catch-all con `NUM_PROBES` requests a rutas aleatorias.

	Reutiliza el `client` que le pasa `core.py` (misma config de timeout,
	verify, follow_redirects). No rellena timeouts extra — si tarda, que tarde.

	Args:
		client: `httpx.Client` ya abierto.
		normalized_base: URL base terminada en `/` (la prepara `core.py`).

	Returns:
		- `Signature` de referencia si se detecta catch-all.
		- `None` si cualquier probe falla por red, devuelve no-200, o las
		  firmas no matchean entre sí.
	"""
	probes: list[Signature] = []
	for _ in range(NUM_PROBES):
		url = urljoin(normalized_base, _random_probe_path())
		try:
			response = client.get(url)
		except httpx.HTTPError:
			return None  # si algún probe falla, mejor no asumir nada
		if response.status_code != 200:
			return None  # sitio con 404 en rutas aleatorias = comportado
		probes.append(Signature.from_response(response))

	# Todas las firmas entre sí tienen que matchear.
	reference = probes[0]
	for other in probes[1:]:
		if not matches(reference, other):
			return None
	return reference
