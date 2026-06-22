"""Tests de `nexus.tools.sqli_probe`.

Tres niveles:
- Tests unitarios de `payloads.py`: regex de errores + render de time payloads.
- Tests unitarios de `rules.py`: clasificación pura error/boolean/time-based.
- Tests e2e del `core.probe`: usan `httpx.MockTransport` inyectado vía el
  parámetro `client=` del probe — más limpio que parchear.
- Tests del `tool.py`: wrapper @tool, parseo de body_json, manejo de errores.

Ejecución:
	pytest tests/test_sqli_probe.py -v
"""

from __future__ import annotations

import importlib
import json
from typing import Any

import httpx
import pytest

from nexus.tools.sqli_probe import core as probe_core
from nexus.tools.sqli_probe.payloads import (
	BOOLEAN_PAIRS,
	DB_ERROR_PATTERNS,
	ERROR_PAYLOADS,
	TIME_PAYLOADS,
	match_db_error,
	render_time_payload,
)
from nexus.tools.sqli_probe.rules import (
	ResponseSnapshot,
	detect_boolean_based,
	detect_error_based,
	detect_time_based,
)
from nexus.tools.sqli_probe import sqli_probe

# Módulo explícito para monkeypatch (evita el shadowing del símbolo
# re-exportado en __init__.py — mismo truco que findings_query).
tool_module = importlib.import_module("nexus.tools.sqli_probe.tool")


@pytest.fixture(autouse=True)
def _bypass_gateway(monkeypatch):
	"""Estos tests verifican el PAYLOAD del wrapper @tool, no el gateway de
	seguridad (cubierto por tests/safety/). Neutralizamos enforce() para que el
	decorador @guard deje pasar la llamada al target de prueba ("http://t/")."""
	import nexus.safety.gateway as _gw

	monkeypatch.setattr(_gw, "enforce", lambda **kwargs: None)


# =============================================================================
# payloads.py
# =============================================================================


def test_error_payloads_no_esta_vacio() -> None:
	assert len(ERROR_PAYLOADS) >= 3
	assert "'" in ERROR_PAYLOADS


def test_boolean_pairs_son_pares_distintos() -> None:
	for true_p, false_p in BOOLEAN_PAIRS:
		assert true_p != false_p, (
			f"par TRUE/FALSE debe diferir: ({true_p!r}, {false_p!r})"
		)


def test_time_payloads_contiene_placeholder_n() -> None:
	for payload in TIME_PAYLOADS:
		assert "{n}" in payload, f"payload time-based sin {{n}}: {payload}"


def test_render_time_payload_sustituye_n() -> None:
	rendered = render_time_payload("' OR SLEEP({n})--", 7)
	assert rendered == "' OR SLEEP(7)--"


def test_match_db_error_detecta_sqlite() -> None:
	body = "Error: SQLite3::SQLException: near \"'\": syntax error"
	assert match_db_error(body) is not None


def test_match_db_error_detecta_mysql() -> None:
	body = "You have an error in your SQL syntax.*MySQL server version"
	assert match_db_error(body) is not None


def test_match_db_error_detecta_postgresql() -> None:
	body = "PostgreSQL ERROR: column \"x\" does not exist"
	assert match_db_error(body) is not None


def test_match_db_error_devuelve_none_en_body_normal() -> None:
	assert match_db_error("<html><body>Hello World</body></html>") is None
	assert match_db_error("") is None


def test_db_error_patterns_son_todos_regex_validos() -> None:
	"""No queremos descubrir un regex inválido en runtime en producción."""
	import re
	for p in DB_ERROR_PATTERNS:
		re.compile(p)  # si falla lanza re.error


# =============================================================================
# rules.py — error-based
# =============================================================================


def _snap(status: int, length: int, elapsed: float, body: str = "") -> ResponseSnapshot:
	return ResponseSnapshot(status=status, length=length, elapsed_seconds=elapsed, body=body)


def test_detect_error_based_con_error_devuelve_patron() -> None:
	resp = _snap(500, 200, 0.1, body="SQLITE_ERROR: unrecognized token")
	assert detect_error_based(resp) is not None


def test_detect_error_based_sin_error_devuelve_none() -> None:
	resp = _snap(200, 200, 0.1, body="<html>ok</html>")
	assert detect_error_based(resp) is None


# =============================================================================
# rules.py — boolean-based
# =============================================================================


def test_boolean_true_igual_a_baseline_y_false_diferente() -> None:
	baseline = _snap(200, 1000, 0.1)
	true_r = _snap(200, 1010, 0.1)   # ~1% dif con baseline
	false_r = _snap(200, 100, 0.1)   # muy distinto
	assert detect_boolean_based(baseline, true_r, false_r) is True


def test_boolean_true_y_false_iguales_no_hay_inyeccion() -> None:
	baseline = _snap(200, 1000, 0.1)
	true_r = _snap(200, 500, 0.1)
	false_r = _snap(200, 500, 0.1)   # idénticas → app ignora payload
	assert detect_boolean_based(baseline, true_r, false_r) is False


def test_boolean_status_distinto_true_false_se_detecta() -> None:
	"""TRUE=200, FALSE=500 con baseline=200 → señal fuerte de inyección."""
	baseline = _snap(200, 1000, 0.1)
	true_r = _snap(200, 1000, 0.1)   # igual al baseline
	false_r = _snap(500, 50, 0.1)    # status distinto
	assert detect_boolean_based(baseline, true_r, false_r) is True


def test_boolean_diferencia_sub_umbral_no_detecta() -> None:
	"""5% es el umbral — si TRUE y FALSE difieren sólo 2% no es señal."""
	baseline = _snap(200, 1000, 0.1)
	true_r = _snap(200, 1000, 0.1)
	false_r = _snap(200, 980, 0.1)   # 2% diff
	assert detect_boolean_based(baseline, true_r, false_r) is False


def test_boolean_login_bypass_false_igual_a_baseline() -> None:
	"""Caso B (login bypass): FALSE ≈ baseline (auth fallida), TRUE ≠ (login OK).

	Descubierto validando contra Juice Shop: la heurística inicial sólo
	cubría el caso A (TRUE ≈ baseline). El login bypass es la simetría —
	con creds malas + payload FALSE seguimos en 401/auth fallida (como el
	baseline), pero payload TRUE abre la sesión y devuelve 200 + token.
	"""
	baseline = _snap(401, 50, 0.1)   # auth fallida genérica
	true_r = _snap(200, 500, 0.1)    # login OK (bypass) — token en body
	false_r = _snap(401, 50, 0.1)    # auth fallida igual al baseline
	assert detect_boolean_based(baseline, true_r, false_r) is True


def test_boolean_caso_c_busqueda_que_amplia() -> None:
	"""Caso C: ni TRUE ni FALSE iguales al baseline, pero divergen fuerte.

	Típico en endpoints de búsqueda donde baseline devuelve 1-2 items,
	TRUE (' OR 1=1--) vuelca toda la tabla y FALSE (' OR 1=2--) vacía.
	"""
	baseline = _snap(200, 300, 0.1)      # 2 productos
	true_r = _snap(200, 15000, 0.1)      # toda la tabla
	false_r = _snap(200, 50, 0.1)        # vacío
	assert detect_boolean_based(baseline, true_r, false_r) is True


# =============================================================================
# rules.py — time-based
# =============================================================================


def test_time_based_baseline_rapido_y_timed_lento_se_detecta() -> None:
	baseline = _snap(200, 100, 0.2)
	timed = _snap(200, 100, 5.5)
	assert detect_time_based(baseline, timed, threshold_seconds=4.0) is True


def test_time_based_baseline_lento_no_se_puede_distinguir() -> None:
	baseline = _snap(200, 100, 1.5)  # de por sí lento
	timed = _snap(200, 100, 5.5)
	assert detect_time_based(baseline, timed, threshold_seconds=4.0) is False


def test_time_based_timed_rapido_no_se_detecta() -> None:
	baseline = _snap(200, 100, 0.2)
	timed = _snap(200, 100, 0.5)
	assert detect_time_based(baseline, timed, threshold_seconds=4.0) is False


# =============================================================================
# core.probe() — e2e con MockTransport
# =============================================================================


def _client_with_handler(handler) -> httpx.Client:
	"""Construye un httpx.Client que enruta todo a `handler` (MockTransport)."""
	return httpx.Client(
		transport=httpx.MockTransport(handler),
		timeout=10.0,
		follow_redirects=True,
	)


def test_probe_sin_puntos_de_inyeccion_no_hace_nada() -> None:
	"""URL sin query y sin body → no hay nada que inyectar → 0 findings."""
	def handler(request: httpx.Request) -> httpx.Response:
		return httpx.Response(200, text="<html>ok</html>")

	with _client_with_handler(handler) as c:
		findings = probe_core.probe("http://test.local/", client=c)
	assert findings == []


def test_probe_detecta_error_based_en_query_param() -> None:
	"""Si el payload con comilla dispara un error SQLite, debemos sacar finding."""
	def handler(request: httpx.Request) -> httpx.Response:
		# Si el valor del param 'q' contiene comilla, devolvemos error SQL.
		if "'" in request.url.params.get("q", ""):
			return httpx.Response(
				500,
				text="SQLite3::SQLException: near \"'\": syntax error",
			)
		return httpx.Response(200, text="<html>sin resultados</html>")

	with _client_with_handler(handler) as c:
		findings = probe_core.probe(
			"http://test.local/search?q=apple", client=c
		)
	error_based = [f for f in findings if "error-based" in f.title]
	assert len(error_based) == 1
	assert error_based[0].severity == "medium"


def test_probe_detecta_boolean_based_en_body_json() -> None:
	"""Body JSON con param vulnerable a boolean — TRUE largo, FALSE vacío."""
	def handler(request: httpx.Request) -> httpx.Response:
		# Body JSON llega como bytes en request.content
		body_text = request.content.decode("utf-8")
		# Heurística del mock: si el email contiene "'1'='1" respondemos largo
		# (login ok), si contiene "'1'='2" respondemos corto (login falla).
		if "'1'='1" in body_text:
			return httpx.Response(200, text="welcome " * 200)
		if "'1'='2" in body_text:
			return httpx.Response(200, text="fail")
		return httpx.Response(200, text="welcome " * 200)  # baseline igual a TRUE

	with _client_with_handler(handler) as c:
		findings = probe_core.probe(
			"http://test.local/rest/user/login",
			method="POST",
			body={"email": "test@test.com", "password": "test"},
			client=c,
		)
	boolean = [f for f in findings if "boolean-based" in f.title]
	assert len(boolean) >= 1
	# El finding debe mencionar el parámetro vulnerable.
	assert any(b.raw_output.get("param") == "email" for b in boolean)
	assert boolean[0].severity == "high"


def test_probe_no_falso_positivo_en_target_seguro() -> None:
	"""Target que ignora todos los payloads (app bien parametrizada) → 0 findings."""
	def handler(request: httpx.Request) -> httpx.Response:
		# Response determinista idéntica independiente del input.
		return httpx.Response(200, text="<html>static</html>")

	with _client_with_handler(handler) as c:
		findings = probe_core.probe(
			"http://test.local/search?q=apple",
			client=c,
		)
	# Puede haber 0 findings — la app no revela info ni cambia con el payload.
	assert all(f.tool == "sqli_probe" for f in findings)
	assert not any("boolean-based" in f.title for f in findings)
	assert not any("error-based" in f.title for f in findings)


def test_probe_fuzzea_todos_los_params_de_body() -> None:
	"""Con 2 campos string en body, ambos se testean (aunque aquí solo uno sale)."""
	seen_payloads_per_field: dict[str, list[str]] = {"email": [], "password": []}

	def handler(request: httpx.Request) -> httpx.Response:
		body: dict[str, Any] = json.loads(request.content.decode("utf-8"))
		for k in ("email", "password"):
			if body.get(k) not in ("test@test.com", "test"):
				seen_payloads_per_field[k].append(body[k])
		return httpx.Response(200, text="ok")

	with _client_with_handler(handler) as c:
		probe_core.probe(
			"http://test.local/login",
			method="POST",
			body={"email": "test@test.com", "password": "test"},
			client=c,
		)

	# Ambos campos deben haber recibido payloads de fuzzing.
	assert len(seen_payloads_per_field["email"]) > 0
	assert len(seen_payloads_per_field["password"]) > 0


def test_probe_no_muta_body_original() -> None:
	"""El dict de body del caller no debe modificarse tras probe()."""
	def handler(_req: httpx.Request) -> httpx.Response:
		return httpx.Response(200, text="ok")

	original = {"email": "test@test.com", "password": "test"}
	snapshot = dict(original)
	with _client_with_handler(handler) as c:
		probe_core.probe(
			"http://test.local/login",
			method="POST",
			body=original,
			client=c,
		)
	assert original == snapshot


# =============================================================================
# tool.py — wrapper @tool
# =============================================================================


def _invoke_tool(tool_obj, **kwargs) -> str:
	"""Igual que en test_findings_query: llama a la lógica interna del FunctionTool."""
	inner = getattr(tool_obj, "func", None) or getattr(tool_obj, "__wrapped__", None)
	if inner is None:
		return tool_obj(**kwargs)
	return inner(**kwargs)


def test_tool_devuelve_json_parseable(monkeypatch) -> None:
	"""Con un probe que devuelve [], el tool debe devolver JSON con count=0."""
	monkeypatch.setattr(tool_module, "probe", lambda *a, **kw: [])
	# Evitar tocar DB real.
	monkeypatch.setattr(tool_module, "make_engine", lambda: None)

	out = _invoke_tool(sqli_probe, url="http://test.local/")
	payload = json.loads(out)
	assert payload["count"] == 0
	assert payload["findings"] == []
	assert payload["target"] == "http://test.local/"
	assert payload["method"] == "GET"


def test_tool_body_json_invalido_devuelve_error(monkeypatch) -> None:
	out = _invoke_tool(
		sqli_probe,
		url="http://test.local/",
		method="POST",
		body_json="{esto no es json",
	)
	payload = json.loads(out)
	assert payload["count"] == 0
	assert "error" in payload
	assert "JSON" in payload["error"] or "json" in payload["error"].lower()


def test_tool_captura_excepciones_internas(monkeypatch) -> None:
	"""Si probe() revienta, el tool NO propaga — devuelve JSON con error."""
	def _boom(*a, **kw):
		raise RuntimeError("bang")

	monkeypatch.setattr(tool_module, "probe", _boom)

	out = _invoke_tool(sqli_probe, url="http://test.local/")
	payload = json.loads(out)
	assert payload["count"] == 0
	assert "error" in payload
	assert "bang" in payload["error"]


def test_tool_parsea_body_json_correctamente(monkeypatch) -> None:
	"""El body_json string debe llegar a probe() como dict."""
	captured: dict[str, Any] = {}

	def _fake_probe(url, *, method, body, time_threshold, sleep_duration):
		captured["body"] = body
		captured["method"] = method
		return []

	monkeypatch.setattr(tool_module, "probe", _fake_probe)
	monkeypatch.setattr(tool_module, "make_engine", lambda: None)

	_invoke_tool(
		sqli_probe,
		url="http://t/",
		method="post",
		body_json='{"email":"a@b.c","password":"x"}',
	)
	assert captured["body"] == {"email": "a@b.c", "password": "x"}
	assert captured["method"] == "post"


def test_tool_count_by_severity_es_correcto(monkeypatch) -> None:
	"""Comprueba el bucketing por severidad en el payload."""
	from nexus.models.finding import Finding

	fake_findings = [
		Finding(tool="sqli_probe", category="web", severity="high", title="a",
			description="", target="http://t/"),
		Finding(tool="sqli_probe", category="web", severity="high", title="b",
			description="", target="http://t/"),
		Finding(tool="sqli_probe", category="web", severity="medium", title="c",
			description="", target="http://t/"),
	]
	monkeypatch.setattr(tool_module, "probe", lambda *a, **kw: fake_findings)
	# Con findings != [] el tool intenta persistir; evitamos tocar DB real.
	def _boom_engine():
		raise RuntimeError("sin DB en este test")
	monkeypatch.setattr(tool_module, "make_engine", _boom_engine)

	out = _invoke_tool(sqli_probe, url="http://t/")
	payload = json.loads(out)
	assert payload["count"] == 3
	assert payload["by_severity"] == {"high": 2, "medium": 1}
	# Como la persistencia falla, debe reportar persist_error sin romper.
	assert "persist_error" in payload
