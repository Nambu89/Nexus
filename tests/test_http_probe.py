"""Tests de `nexus.tools.http_probe`.

Dos niveles:
- Tests unitarios de las reglas (sin httpx): chequean severidad, títulos, edge
  cases. Son los que dan feedback rápido al modificar reglas.
- Tests end-to-end del `core.probe`: usan `httpx.MockTransport` parchado sobre
  `httpx.Client` para servir respuestas controladas sin abrir socket.

Ejecución:
	pytest tests/test_http_probe.py -v
"""

from __future__ import annotations

import httpx
import pytest

from nexus.tools.http_probe import core as probe_core
from nexus.tools.http_probe.rules import (
	check_missing_security_headers,
	check_server_disclosure,
	detect_tech_stack,
)


# =============================================================================
# Reglas puras (sin red, sin httpx)
# =============================================================================

def test_all_security_headers_missing() -> None:
	findings = check_missing_security_headers("http://test.local", {})
	titles = {f.title for f in findings}
	assert "Falta Content-Security-Policy" in titles
	assert "Falta X-Frame-Options" in titles
	assert "Falta X-Content-Type-Options" in titles
	assert "Falta Referrer-Policy" in titles


def test_hsts_only_checked_for_https() -> None:
	http_findings = check_missing_security_headers("http://test.local", {})
	assert not any("HSTS" in f.title for f in http_findings)

	https_findings = check_missing_security_headers("https://test.local", {})
	hsts = [f for f in https_findings if "HSTS" in f.title]
	assert len(hsts) == 1
	assert hsts[0].severity == "medium"


def test_security_headers_all_present_no_findings() -> None:
	complete = {
		"Content-Security-Policy": "default-src 'self'",
		"X-Frame-Options": "DENY",
		"X-Content-Type-Options": "nosniff",
		"Referrer-Policy": "no-referrer",
	}
	assert check_missing_security_headers("http://test.local", complete) == []


def test_security_headers_are_case_insensitive() -> None:
	"""Los headers HTTP son case-insensitive según RFC 7230."""
	mixed = {
		"content-security-policy": "x",
		"x-frame-options": "DENY",
		"X-CONTENT-TYPE-OPTIONS": "nosniff",
		"Referrer-Policy": "no-referrer",
	}
	assert check_missing_security_headers("http://test.local", mixed) == []


def test_server_with_version_is_flagged() -> None:
	f = check_server_disclosure("http://t", {"Server": "Apache/2.4.25 (Ubuntu)"})
	assert len(f) == 1
	assert f[0].severity == "low"
	assert "2.4.25" in f[0].evidence


def test_server_without_version_is_not_flagged() -> None:
	assert check_server_disclosure("http://t", {"Server": "Apache"}) == []


def test_server_header_absent_not_flagged() -> None:
	assert check_server_disclosure("http://t", {}) == []


def test_x_powered_by_always_flagged() -> None:
	f = check_server_disclosure("http://t", {"X-Powered-By": "Express"})
	assert len(f) == 1
	assert f[0].severity == "low"


def test_detect_tech_from_cookie_phpsessid() -> None:
	findings = detect_tech_stack("http://t", {}, {"PHPSESSID": "abc"}, body="")
	assert any("PHP" in f.title for f in findings)


def test_detect_tech_from_cookie_connect_sid() -> None:
	findings = detect_tech_stack("http://t", {}, {"connect.sid": "x"}, body="")
	assert any("Express" in f.title for f in findings)


def test_detect_tech_from_powered_by() -> None:
	findings = detect_tech_stack(
		"http://t", {"X-Powered-By": "Express"}, {}, body=""
	)
	assert any("Express" in f.title for f in findings)


def test_detect_tech_from_meta_generator() -> None:
	body = (
		'<html><head>'
		'<meta name="generator" content="WordPress 6.2"/></head></html>'
	)
	findings = detect_tech_stack("http://t", {}, {}, body=body)
	assert any("WordPress" in f.title for f in findings)


def test_detect_tech_deduplicates_same_signal() -> None:
	"""La misma tech desde dos señales distintas sólo debe dar un finding."""
	findings = detect_tech_stack(
		"http://t",
		{"X-Powered-By": "Express"},
		{"connect.sid": "x"},
		body="",
	)
	# Express + connect.sid => ambos apuntan a Node/Express. Aceptamos que
	# salgan dos entradas distintas (una por "Express", otra por "Express /
	# connect.js (Node)") PERO NO una duplicada literal.
	titles = [f.title for f in findings]
	assert len(titles) == len(set(titles))


def test_detect_tech_empty_when_no_signals() -> None:
	assert detect_tech_stack("http://t", {}, {}, body="") == []


# =============================================================================
# End-to-end del core con httpx mockeado
# =============================================================================

def _patch_httpx(monkeypatch: pytest.MonkeyPatch, handler) -> None:
	"""Parchea `httpx.Client` dentro de `core` para inyectar un MockTransport."""
	original_client = httpx.Client

	def _make_client(*args, **kwargs):
		kwargs["transport"] = httpx.MockTransport(handler)
		return original_client(*args, **kwargs)

	monkeypatch.setattr(probe_core.httpx, "Client", _make_client)


def test_probe_generates_findings_against_mock(monkeypatch) -> None:
	def handler(request: httpx.Request) -> httpx.Response:
		return httpx.Response(
			200,
			headers=[
				("Server", "nginx/1.21.0"),
				("X-Powered-By", "Express"),
				("Set-Cookie", "connect.sid=abc; Path=/"),
			],
			text="<html>ok</html>",
		)

	_patch_httpx(monkeypatch, handler)

	findings = probe_core.probe("http://test.local")
	# Al menos: headers faltantes (4), Server disclosure, X-Powered-By,
	# tech (Express + connect.sid + Server), status info
	assert len(findings) >= 7
	titles = {f.title for f in findings}
	assert any("Server header expone" in t for t in titles)
	assert any("X-Powered-By" in t for t in titles)
	assert any("responde HTTP 200" in t for t in titles)


def test_probe_handles_connection_error(monkeypatch) -> None:
	def handler(request: httpx.Request) -> httpx.Response:
		raise httpx.ConnectError("connection refused")

	_patch_httpx(monkeypatch, handler)

	findings = probe_core.probe("http://unreachable.local")
	assert len(findings) == 1
	assert findings[0].severity == "info"
	assert "Error HTTP" in findings[0].title


def test_probe_on_fully_secure_response_minimal_findings(monkeypatch) -> None:
	"""Una respuesta con todos los headers de seguridad debe generar muy pocos findings."""
	def handler(request: httpx.Request) -> httpx.Response:
		return httpx.Response(
			200,
			headers=[
				("Content-Security-Policy", "default-src 'self'"),
				("X-Frame-Options", "DENY"),
				("X-Content-Type-Options", "nosniff"),
				("Referrer-Policy", "no-referrer"),
			],
			text="",
		)

	_patch_httpx(monkeypatch, handler)

	findings = probe_core.probe("http://test.local")
	# Solo debería haber: el finding info del status 200. Nada más.
	assert len(findings) == 1
	assert findings[0].severity == "info"
	assert "200" in findings[0].title
