"""Tests de nexus.tools.command_injection."""
from __future__ import annotations

import importlib
import json

import httpx
import pytest

from nexus.tools.command_injection import core as cmdi_core
from nexus.tools.command_injection.payloads import SEPARATORS, render_blind, render_inband
from nexus.tools.command_injection.rules import (
    ResponseSnapshot,
    detect_blind,
    detect_inband,
)
from nexus.tools.command_injection import command_injection

tool_module = importlib.import_module("nexus.tools.command_injection.tool")


@pytest.fixture(autouse=True)
def _bypass_gateway(monkeypatch):
    import nexus.safety.gateway as _gw
    monkeypatch.setattr(_gw, "enforce", lambda **k: None)


# --- rules (pure) ---
def test_detect_inband_marker_present():
    assert detect_inband("output: CMDIab42 done", "CMDIab42") is True


def test_detect_inband_reflection_absent():
    # La app refleja el literal sin computar la aritmética -> NO dispara.
    assert detect_inband("echo CMDIab$((6*7))", "CMDIab42") is False


def test_detect_blind_slow_when_baseline_fast():
    base = ResponseSnapshot(200, 10, 0.1, "")
    timed = ResponseSnapshot(200, 10, 5.2, "")
    assert detect_blind(base, timed, threshold_seconds=4.0) is True


def test_detect_blind_false_when_baseline_slow():
    base = ResponseSnapshot(200, 10, 2.0, "")
    timed = ResponseSnapshot(200, 10, 5.2, "")
    assert detect_blind(base, timed, threshold_seconds=4.0) is False


def test_separators_nonempty():
    assert len(SEPARATORS) >= 4
    assert render_inband(";", "TOK").endswith("TOK") or "TOK" in render_inband(";", "TOK")
    assert "sleep" in render_blind(";", 5)


# --- core (mocked) ---
def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_probe_detects_inband_rce():
    def handler(request: httpx.Request) -> httpx.Response:
        # Simula un shell que ejecutó `echo <expr>`: computa $((6*7)) -> 42.
        val = request.url.params.get("host", "")
        out = val
        if "echo " in val:
            out = val.split("echo ", 1)[1]
        out = out.replace("$((6*7))", "42")  # el shell resuelve la aritmética
        return httpx.Response(200, text=f"PING {out}")

    findings = cmdi_core.probe("http://127.0.0.1:8081/p?host=127.0.0.1",
                               client=_client(handler))
    assert any(f.severity == "critical" for f in findings)
    assert all(f.tool == "command_injection" for f in findings)


def test_probe_reflection_only_is_not_rce():
    # App que SOLO refleja el input (sin shell): el literal $((6*7)) vuelve crudo,
    # nunca el producto 42 -> NO debe reportar RCE (fix del falso positivo).
    def handler(request: httpx.Request) -> httpx.Response:
        val = request.url.params.get("host", "")
        return httpx.Response(200, text=f"PING {val}")  # reflexión verbatim

    assert cmdi_core.probe("http://127.0.0.1:8081/p?host=127.0.0.1",
                           client=_client(handler)) == []


def test_probe_no_injection_no_findings():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="PING ok")

    assert cmdi_core.probe("http://127.0.0.1:8081/p?host=127.0.0.1",
                           client=_client(handler)) == []


# --- tool wrapper ---
def test_tool_returns_json_shape(monkeypatch):
    monkeypatch.setattr(tool_module, "probe", lambda *a, **k: [])
    out = json.loads(command_injection.func("http://127.0.0.1:8081/p?host=1"))
    assert out["count"] == 0 and out["findings"] == []
