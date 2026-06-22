"""El path EXPLOIT->HITL del gateway para command_injection (target en allowlist).

Valida end-to-end que Risk.EXPLOIT enruta por HITL: sin tty deniega; con
aprobación procede. El target 127.0.0.1:8081 está en CONFIG.scope_allowlist y
resuelve localmente (sin red).
"""
from __future__ import annotations

import json

import nexus.safety.gateway as g
import nexus.safety.hitl as hitl
import nexus.tools.command_injection.tool as cmdi_tool
from nexus.models.finding import Finding
from nexus.tools.command_injection import command_injection


def test_exploit_denied_without_tty(monkeypatch):
    # Gateway real, target del lab allowlisted, no-tty -> HITL deniega -> blocked.
    monkeypatch.setattr(hitl.sys.stdin, "isatty", lambda: False)
    out = json.loads(command_injection.func("http://127.0.0.1:8081/p?host=1"))
    assert "blocked by policy" in out["blocked"]


def test_exploit_proceeds_when_confirmed(monkeypatch):
    # Aprobado por humano -> el gateway deja pasar -> corre la tool (probe stub).
    monkeypatch.setattr(g, "confirm", lambda **k: True)
    fake = [Finding(tool="command_injection", category="web", severity="critical",
                    title="RCE", description="d", target="http://127.0.0.1:8081/p?host=1")]
    monkeypatch.setattr(cmdi_tool, "probe", lambda *a, **k: fake)
    out = json.loads(command_injection.func("http://127.0.0.1:8081/p?host=1"))
    assert "blocked" not in out
    assert out["count"] == 1
