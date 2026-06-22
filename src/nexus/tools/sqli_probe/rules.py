"""Reglas de clasificación puras para sqli_probe.

Todas las funciones son deterministas y no tocan la red ni la DB. Reciben
datos ya obtenidos (body, length, elapsed) y devuelven un veredicto.

Esto nos permite testear la lógica de detección aislada de httpx.
"""

from __future__ import annotations

from dataclasses import dataclass

from nexus.tools.sqli_probe.payloads import match_db_error

# =============================================================================
# Tipos auxiliares — ResponseSnapshot
# =============================================================================


@dataclass(frozen=True)
class ResponseSnapshot:
	"""Captura mínima de una respuesta HTTP para comparar en las reglas.

	No usamos httpx.Response directamente en las reglas para poder testear
	sin montar un cliente httpx. `core.py` fabrica ResponseSnapshot a partir
	de la respuesta real.
	"""

	status: int
	length: int
	elapsed_seconds: float
	body: str  # puede venir truncado por el core


# =============================================================================
# Error-based
# =============================================================================


def detect_error_based(response: ResponseSnapshot) -> str | None:
	"""Busca un patrón de error de DB en el body. Devuelve el patrón o None.

	El valor devuelto sirve como evidencia textual en el Finding. Basta con
	un match para señalar inyección error-based (severity=medium porque un
	solo error no prueba siempre que sea inyectable — puede ser exception
	handling pobre).
	"""
	return match_db_error(response.body)


# =============================================================================
# Boolean-based blind
# =============================================================================

# Umbral relativo de diferencia de length entre TRUE y FALSE.
# 5% cubre el caso típico de "resultado visible" vs "página vacía" sin
# levantar alarmas con micro-variaciones (timestamps renderizados, CSRF
# tokens regenerados, etc.).
_BOOLEAN_LENGTH_DELTA = 0.05


def _similar(a: ResponseSnapshot, b: ResponseSnapshot, delta: float) -> bool:
	"""True si dos responses son 'iguales' a efectos de boolean-based.

	Criterio: mismo status y length dentro del ±delta relativo del máximo.
	Usamos max para evitar división por cero y para que el umbral tenga
	significado incluso si una response es muy corta.
	"""
	if a.status != b.status:
		return False
	max_len = max(a.length, b.length, 1)
	diff = abs(a.length - b.length) / max_len
	return diff <= delta


def detect_boolean_based(
	baseline: ResponseSnapshot,
	true_resp: ResponseSnapshot,
	false_resp: ResponseSnapshot,
	*,
	delta: float = _BOOLEAN_LENGTH_DELTA,
) -> bool:
	"""True si el par TRUE/FALSE sugiere inyección boolean-based.

	Cubrimos tres patrones típicos:

	- **Caso A — búsqueda simple**: TRUE ≈ baseline, FALSE ≠. Un SELECT con
	  `' OR 1=1--` devuelve lo mismo que la query normal; con `' OR 1=2--`
	  no devuelve nada o rompe.

	- **Caso B — login bypass**: FALSE ≈ baseline, TRUE ≠ baseline. El
	  login con creds malas + `' OR 1=2--` sigue fallando igual que sin
	  payload; con `' OR 1=1--` entra y cambia la response (token, 200,
	  body mucho mayor). Este es el caso que nos faltaba — descubierto
	  validando contra Juice Shop `/rest/user/login`.

	- **Caso C — búsqueda que amplía**: ni TRUE ni FALSE se parecen al
	  baseline (porque baseline devolvía 1-2 resultados, TRUE devuelve
	  toda la tabla y FALSE devuelve vacío). Aceptamos si TRUE y FALSE
	  difieren fuerte entre sí (≥ 3×delta) para evitar falsos positivos
	  con variaciones triviales (tokens CSRF, timestamps, etc.).

	En todos los casos exigimos primero que TRUE ≠ FALSE — si son iguales
	la app ignora el payload y no hay nada que reportar.
	"""
	# La app ignora el payload → ambas responses indistinguibles.
	if _similar(true_resp, false_resp, delta):
		return False

	# Caso A.
	if _similar(true_resp, baseline, delta):
		return True

	# Caso B — login bypass y similares.
	if _similar(false_resp, baseline, delta):
		return True

	# Caso C — ambas difieren del baseline pero entre sí divergen mucho.
	max_len = max(baseline.length, true_resp.length, false_resp.length, 1)
	diff_true_false = abs(true_resp.length - false_resp.length) / max_len
	return diff_true_false > delta * 3


# =============================================================================
# Time-based blind
# =============================================================================


def detect_time_based(
	baseline: ResponseSnapshot,
	timed: ResponseSnapshot,
	*,
	threshold_seconds: float,
) -> bool:
	"""True si la response con payload SLEEP tardó mucho más que el baseline.

	Heurística:
	- Baseline tiene que ser "rápida" (< 1s) — si la app de por sí es lenta
	  no podemos distinguir un SLEEP real de un framework pesado.
	- `timed.elapsed_seconds` debe superar el threshold.

	No verificamos con un segundo intento para mantener la tool barata.
	Confiamos en que el lab es determinista. En producción esta heurística
	necesitaría múltiples medidas — aquí no vamos a producción.
	"""
	if baseline.elapsed_seconds >= 1.0:
		return False
	return timed.elapsed_seconds >= threshold_seconds
