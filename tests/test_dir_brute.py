"""Tests de `nexus.tools.dir_brute`.

Dos niveles:
- Reglas / wordlist: chequeos puros, sin red.
- Core end-to-end: `httpx.MockTransport` parchado sobre `httpx.Client` para
  servir respuestas controladas sin abrir socket.

Ejecución:
	pytest tests/test_dir_brute.py -v
"""

from __future__ import annotations

import httpx
import pytest

from nexus.tools.dir_brute import core as brute_core
from nexus.tools.dir_brute.rules import classify
from nexus.tools.dir_brute.wordlist import DEFAULT_WORDLIST


# =============================================================================
# Wordlist
# =============================================================================

def test_wordlist_has_expected_size() -> None:
	"""~100 paths embebidos (80-150 como margen razonable)."""
	assert 80 <= len(DEFAULT_WORDLIST) <= 150


def test_wordlist_no_duplicates() -> None:
	assert len(DEFAULT_WORDLIST) == len(set(DEFAULT_WORDLIST))


def test_wordlist_no_leading_slashes() -> None:
	"""Convención: paths SIN '/' al inicio para que urljoin funcione bien."""
	offenders = [p for p in DEFAULT_WORDLIST if p.startswith("/")]
	assert offenders == [], f"Paths con '/' inicial: {offenders}"


def test_wordlist_contains_key_sensitive_paths() -> None:
	"""Sanity: no queremos que alguien borre accidentalmente .env o .git."""
	must_have = {".env", ".git/HEAD", "admin", "robots.txt", "phpmyadmin"}
	assert must_have.issubset(set(DEFAULT_WORDLIST))


# =============================================================================
# Rules (classify)
# =============================================================================

def test_classify_env_200_is_critical() -> None:
	verdict = classify(".env", 200)
	assert verdict is not None
	sev, title = verdict
	assert sev == "critical"
	assert ".env" in title


def test_classify_git_head_200_is_critical() -> None:
	verdict = classify(".git/HEAD", 200)
	assert verdict is not None
	assert verdict[0] == "critical"


def test_classify_dump_sql_200_is_critical() -> None:
	assert classify("dump.sql", 200)[0] == "critical"  # type: ignore[index]


def test_classify_admin_200_is_high() -> None:
	assert classify("admin", 200)[0] == "high"  # type: ignore[index]


def test_classify_phpmyadmin_200_is_high() -> None:
	assert classify("phpmyadmin", 200)[0] == "high"  # type: ignore[index]


def test_classify_generic_200_is_info() -> None:
	assert classify("robots.txt", 200)[0] == "info"  # type: ignore[index]


def test_classify_404_is_none() -> None:
	assert classify("admin", 404) is None


def test_classify_500_is_none() -> None:
	assert classify("admin", 500) is None


def test_classify_admin_403_is_low() -> None:
	"""403 en path sensible → existe pero protegido."""
	assert classify("admin", 403)[0] == "low"  # type: ignore[index]


def test_classify_env_401_is_low() -> None:
	assert classify(".env", 401)[0] == "low"  # type: ignore[index]


def test_classify_random_401_is_info() -> None:
	"""401 en path no sensible → sólo info."""
	assert classify("random-endpoint", 401)[0] == "info"  # type: ignore[index]


def test_classify_302_is_info() -> None:
	assert classify("login", 302)[0] == "info"  # type: ignore[index]


# =============================================================================
# Core end-to-end con httpx mockeado
# =============================================================================

def _patch_httpx(monkeypatch: pytest.MonkeyPatch, handler) -> None:
	"""Parchea `httpx.Client` dentro de `core` para inyectar un MockTransport."""
	original_client = httpx.Client

	def _make_client(*args, **kwargs):
		kwargs["transport"] = httpx.MockTransport(handler)
		return original_client(*args, **kwargs)

	monkeypatch.setattr(brute_core.httpx, "Client", _make_client)


def test_brute_detects_env_exposure(monkeypatch) -> None:
	def handler(request: httpx.Request) -> httpx.Response:
		if request.url.path == "/.env":
			return httpx.Response(200, text="DB_PASSWORD=secret")
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute(
		"http://test.local",
		wordlist=(".env", "admin", "robots.txt"),
	)
	critical = [f for f in findings if f.severity == "critical"]
	assert len(critical) == 1
	assert ".env" in critical[0].title


def test_brute_detects_admin_200_as_high(monkeypatch) -> None:
	def handler(request: httpx.Request) -> httpx.Response:
		if request.url.path == "/admin":
			return httpx.Response(200, text="<html>admin</html>")
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute(
		"http://test.local",
		wordlist=("admin", ".env"),
	)
	high = [f for f in findings if f.severity == "high"]
	assert len(high) == 1


def test_brute_all_404_only_summary(monkeypatch) -> None:
	"""Si nada matchea, queda sólo el finding info del resumen."""
	def handler(request: httpx.Request) -> httpx.Response:
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute("http://test.local", wordlist=(".env", "admin"))
	assert len(findings) == 1
	assert findings[0].severity == "info"
	assert "completado" in findings[0].title


def test_brute_handles_network_error_per_path(monkeypatch) -> None:
	"""Un error de red en un path no debe matar el barrido entero."""
	def handler(request: httpx.Request) -> httpx.Response:
		if request.url.path == "/admin":
			raise httpx.ConnectError("down")
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute(
		"http://test.local",
		wordlist=("admin", ".env"),
	)
	# Sólo el resumen: admin errorea, .env es 404 (no interesante).
	assert len(findings) == 1
	assert findings[0].severity == "info"
	assert "1 errores" in findings[0].description


def test_brute_403_on_sensitive_is_low(monkeypatch) -> None:
	def handler(request: httpx.Request) -> httpx.Response:
		if request.url.path == "/admin":
			return httpx.Response(403)
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute("http://test.local", wordlist=("admin",))
	low = [f for f in findings if f.severity == "low"]
	assert len(low) == 1


def test_brute_302_redirect_is_info(monkeypatch) -> None:
	"""follow_redirects=False debe dejar el 302 tal cual."""
	def handler(request: httpx.Request) -> httpx.Response:
		if request.url.path == "/login":
			return httpx.Response(302, headers=[("Location", "/home")])
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute("http://test.local", wordlist=("login",))
	# login con 302 → info + resumen = 2 findings, 1 no-resumen con info sobre el redirect
	info_redirects = [
		f for f in findings if f.severity == "info" and "redirige" in f.title
	]
	assert len(info_redirects) == 1


def test_brute_uses_default_wordlist_when_none(monkeypatch) -> None:
	"""Sin wordlist explícita, debe usar DEFAULT_WORDLIST completa.

	Nota: +1 probe al inicio por la detección de catch-all. `detect_catchall`
	hace short-circuit al primer probe que no devuelva 200, así que con un
	handler que responde 404 a todo sólo se ejecuta 1 probe (no los 2
	posibles) antes de abortar y pasar al barrido real.
	"""
	call_count = 0

	def handler(request: httpx.Request) -> httpx.Response:
		nonlocal call_count
		call_count += 1
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute("http://test.local")
	assert call_count == len(DEFAULT_WORDLIST) + 1  # wordlist + 1 probe (short-circuit en 404)
	# Todos 404 → ni catch-all ni hits reales: sólo el resumen.
	assert len(findings) == 1


def test_brute_base_url_without_trailing_slash(monkeypatch) -> None:
	"""Sin '/' al final, urljoin no debe comerse segmentos del path base."""
	requested: list[str] = []

	def handler(request: httpx.Request) -> httpx.Response:
		requested.append(str(request.url))
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	brute_core.brute("http://test.local", wordlist=("admin",))
	# Filtramos los probes de catch-all (paths __nexus_probe_...)
	real = [u for u in requested if "__nexus_probe_" not in u]
	assert real == ["http://test.local/admin"]


def test_brute_summary_has_expected_evidence(monkeypatch) -> None:
	"""Verifica que el finding-resumen tiene stats coherentes."""
	def handler(request: httpx.Request) -> httpx.Response:
		# Los probes de catch-all (path __nexus_probe_...) devuelven 404 para
		# no activar la lógica de catch-all en este test.
		if "__nexus_probe_" in request.url.path:
			return httpx.Response(404)
		if request.url.path == "/admin":
			return httpx.Response(200)
		if request.url.path == "/.env":
			return httpx.Response(200)
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute(
		"http://test.local",
		wordlist=("admin", ".env", "robots.txt"),
	)
	summary = findings[-1]
	assert summary.severity == "info"
	assert "checked=3" in summary.evidence
	assert "errors=0" in summary.evidence
	# hits: admin (high) + .env (critical) = 2
	assert "hits=2" in summary.evidence


# =============================================================================
# Catch-all detection — unit tests de Signature y matches
# =============================================================================

from nexus.tools.dir_brute.catchall import (  # noqa: E402
	Signature,
	detect_catchall,
	matches as sig_matches,
)


def _mk_sig(status: int = 200, length: int = 100, md5: str = "a" * 32) -> Signature:
	return Signature(status=status, content_length=length, body_md5=md5)


def test_signature_from_response_captures_fields() -> None:
	resp = httpx.Response(200, text="hello world")
	sig = Signature.from_response(resp)
	assert sig.status == 200
	assert sig.content_length == len(b"hello world")
	assert len(sig.body_md5) == 32  # hexdigest md5


def test_matches_identical_signatures() -> None:
	a = _mk_sig()
	assert sig_matches(a, a) is True


def test_matches_different_status_is_false() -> None:
	a = _mk_sig(status=200)
	b = _mk_sig(status=404)
	assert sig_matches(a, b) is False


def test_matches_same_md5_different_length_is_true() -> None:
	"""Mismo md5 del prefijo = mismo body_head → catch-all aunque length difiera."""
	a = _mk_sig(length=100, md5="x" * 32)
	b = _mk_sig(length=999, md5="x" * 32)
	assert sig_matches(a, b) is True


def test_matches_different_md5_same_length_is_true() -> None:
	"""Distinto md5 pero misma length → cuerpo dinámico tipo CSRF token."""
	a = _mk_sig(length=500, md5="a" * 32)
	b = _mk_sig(length=500, md5="b" * 32)
	assert sig_matches(a, b) is True


def test_matches_different_md5_length_within_tolerance_is_true() -> None:
	"""10 % de tolerancia: 1000 vs 1050 (diff 5 %) → match."""
	a = _mk_sig(length=1000, md5="a" * 32)
	b = _mk_sig(length=1050, md5="b" * 32)
	assert sig_matches(a, b) is True


def test_matches_different_md5_length_outside_tolerance_is_false() -> None:
	"""1000 vs 2000 (diff 50 %) → no match."""
	a = _mk_sig(length=1000, md5="a" * 32)
	b = _mk_sig(length=2000, md5="b" * 32)
	assert sig_matches(a, b) is False


def test_matches_zero_length_requires_exact_equality() -> None:
	a = _mk_sig(length=0, md5="a" * 32)
	b = _mk_sig(length=0, md5="b" * 32)
	# md5 distintos, length 0 == 0: exigimos length exacta y es 0 == 0 → True
	assert sig_matches(a, b) is True
	c = _mk_sig(length=5, md5="b" * 32)
	assert sig_matches(a, c) is False


# =============================================================================
# detect_catchall() — integration con httpx mockeado
# =============================================================================

def test_detect_catchall_none_on_404(monkeypatch) -> None:
	"""Rutas aleatorias devuelven 404 → no hay catch-all."""
	def handler(request: httpx.Request) -> httpx.Response:
		return httpx.Response(404)

	_patch_httpx(monkeypatch, handler)

	with httpx.Client(transport=httpx.MockTransport(handler)) as client:
		assert detect_catchall(client, "http://test.local/") is None


def test_detect_catchall_detects_identical_200(monkeypatch) -> None:
	"""Ambos probes 200 con MISMO body → catch-all detectado."""
	body = "<html>SPA generic</html>"

	def handler(request: httpx.Request) -> httpx.Response:
		return httpx.Response(200, text=body)

	with httpx.Client(transport=httpx.MockTransport(handler)) as client:
		sig = detect_catchall(client, "http://test.local/")
	assert sig is not None
	assert sig.status == 200
	assert sig.content_length == len(body.encode())


def test_detect_catchall_detects_dynamic_body_same_length() -> None:
	"""Bodies distintos (CSRF token fake) pero content_length igual → catch-all."""
	counter = {"i": 0}

	def handler(request: httpx.Request) -> httpx.Response:
		# Dos bodies con mismo LEN pero contenido distinto.
		counter["i"] += 1
		token = f"{counter['i']:04d}"  # 4 chars siempre
		return httpx.Response(200, text=f"<html>tok={token}</html>")

	with httpx.Client(transport=httpx.MockTransport(handler)) as client:
		sig = detect_catchall(client, "http://test.local/")
	assert sig is not None


def test_detect_catchall_none_on_different_sizes() -> None:
	"""200 en ambos pero tamaños muy distintos → NO es catch-all."""
	counter = {"i": 0}

	def handler(request: httpx.Request) -> httpx.Response:
		counter["i"] += 1
		# probe 1: body corto; probe 2: body muy largo
		body = "x" * (100 if counter["i"] == 1 else 10_000)
		return httpx.Response(200, text=body)

	with httpx.Client(transport=httpx.MockTransport(handler)) as client:
		assert detect_catchall(client, "http://test.local/") is None


def test_detect_catchall_none_on_network_error() -> None:
	"""Si algún probe falla por red, no asumimos nada."""
	def handler(request: httpx.Request) -> httpx.Response:
		raise httpx.ConnectError("down")

	with httpx.Client(transport=httpx.MockTransport(handler)) as client:
		assert detect_catchall(client, "http://test.local/") is None


# =============================================================================
# brute() con catch-all — comportamiento integrado
# =============================================================================

def test_brute_emits_catchall_finding_when_detected(monkeypatch) -> None:
	"""Cuando hay catch-all, aparece el finding 'Catch-all detectado'."""
	def handler(request: httpx.Request) -> httpx.Response:
		return httpx.Response(200, text="<html>SPA</html>")

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute("http://test.local", wordlist=(".env",))
	titles = [f.title for f in findings]
	assert any("Catch-all detectado" in t for t in titles)


def test_brute_downgrades_sensitive_hit_when_catchall_matches(monkeypatch) -> None:
	"""SPA catch-all: /.env devuelve el body genérico → info (no critical)."""
	def handler(request: httpx.Request) -> httpx.Response:
		return httpx.Response(200, text="<html>SPA generic</html>")

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute(
		"http://test.local",
		wordlist=(".env", "admin"),
	)
	# No debe haber ningún critical/high: todo matchea el catch-all.
	criticals = [f for f in findings if f.severity == "critical"]
	highs = [f for f in findings if f.severity == "high"]
	assert criticals == []
	assert highs == []
	# Debe haber findings info con el título de SPA.
	spa_findings = [f for f in findings if "probablemente catch-all" in f.title]
	assert len(spa_findings) == 2  # .env y admin


def test_brute_keeps_sensitive_hit_when_content_differs(monkeypatch) -> None:
	"""SPA catch-all pero /.env devuelve contenido REAL distinto → sigue critical."""
	spa_body = "<html>SPA generic content here</html>" * 10  # ~370 bytes

	def handler(request: httpx.Request) -> httpx.Response:
		# .env con contenido real muy distinto al SPA body
		if request.url.path == "/.env":
			return httpx.Response(200, text="DB_PASSWORD=secret123")
		# Resto (probes y demás) → SPA body
		return httpx.Response(200, text=spa_body)

	_patch_httpx(monkeypatch, handler)

	findings = brute_core.brute(
		"http://test.local",
		wordlist=(".env", "admin"),
	)
	criticals = [f for f in findings if f.severity == "critical"]
	assert len(criticals) == 1
	assert ".env" in criticals[0].title
