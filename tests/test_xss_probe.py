"""Tests de nexus.tools.xss_probe."""
from __future__ import annotations

import importlib
import json

import httpx
import pytest

from nexus.tools.xss_probe import core as xss_core
from nexus.tools.xss_probe.payloads import XSS_CONTEXTS, render_payload
from nexus.tools.xss_probe.rules import classify_reflection
from nexus.tools.xss_probe import xss_probe

tool_module = importlib.import_module("nexus.tools.xss_probe.tool")


@pytest.fixture(autouse=True)
def _bypass_gateway(monkeypatch):
    import nexus.safety.gateway as _gw
    monkeypatch.setattr(_gw, "enforce", lambda **k: None)


# --- rules (pure) ---
def test_classify_unescaped():
    assert classify_reflection("<x><nxss1>!", "<nxss1>") == "unescaped"


def test_classify_escaped():
    assert classify_reflection("&lt;nxss1&gt; safe", "<nxss1>") == "escaped"


def test_classify_absent():
    assert classify_reflection("nothing here", "<nxss1>") == "absent"


def test_three_contexts_exist():
    names = {c[0] for c in XSS_CONTEXTS}
    assert names == {"raw_html", "attribute", "script"}


def test_render_payload_inserts_marker():
    out = render_payload("<{marker}>", "nxssAB")
    assert out == "<nxssAB>"


# --- core (mocked network) ---
def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_probe_detects_unescaped_reflection():
    def handler(request: httpx.Request) -> httpx.Response:
        # Reflect the raw query value back unescaped.
        val = request.url.params.get("q", "")
        return httpx.Response(200, text=f"<html>results for {val}</html>")

    findings = xss_core.probe("http://127.0.0.1:3000/s?q=hi", client=_client(handler))
    assert any(f.severity == "high" for f in findings)
    assert all(f.tool == "xss_probe" for f in findings)


def test_probe_escaped_is_info_not_high():
    import html as _html

    def handler(request: httpx.Request) -> httpx.Response:
        val = request.url.params.get("q", "")
        return httpx.Response(200, text=f"<html>{_html.escape(val)}</html>")

    findings = xss_core.probe("http://127.0.0.1:3000/s?q=hi", client=_client(handler))
    assert any(f.severity == "info" for f in findings)   # emitió un Finding info
    assert all(f.severity != "high" for f in findings)   # ninguno high


def test_probe_no_reflection_no_findings():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>static</html>")

    assert xss_core.probe("http://127.0.0.1:3000/s?q=hi", client=_client(handler)) == []


# --- tool wrapper ---
def test_tool_returns_json_shape(monkeypatch):
    monkeypatch.setattr(tool_module, "probe", lambda *a, **k: [])
    out = json.loads(xss_probe.func("http://127.0.0.1:3000/s?q=hi"))
    assert out["count"] == 0
    assert out["findings"] == []
    assert out["target"] == "http://127.0.0.1:3000/s?q=hi"
