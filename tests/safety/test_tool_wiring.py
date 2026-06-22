"""Las 4 tools existentes pasan por el gateway pre-acción.

Verifica que un target fuera de scope devuelve el JSON 'blocked' y que la acción
de red (probe/scan) NUNCA se ejecuta.
"""
import json

import nexus.safety.gateway as g
import nexus.tools.http_probe.tool as http_tool
import nexus.tools.nmap.tool as nmap_tool


def _force_block(monkeypatch, tmp_path):
    # Allowlist vacía -> el gateway deniega todo (default-deny).
    monkeypatch.setattr(
        g, "_runtime_params",
        lambda: ((), tmp_path / "a.log", tmp_path / ".nexus-kill"),
    )


def test_http_probe_blocked_does_not_hit_network(monkeypatch, tmp_path):
    _force_block(monkeypatch, tmp_path)
    called = {"hit": False}

    def fake_probe(url):
        called["hit"] = True
        return []

    monkeypatch.setattr(http_tool, "probe", fake_probe)
    # `http_probe` es un FunctionTool (@tool); su wrapper @guard está en `.func`.
    out = http_tool.http_probe.func("http://evil.test/x")
    payload = json.loads(out)
    assert "blocked by policy" in payload["blocked"]
    assert called["hit"] is False  # la red nunca se tocó


def test_nmap_blocked_does_not_scan(monkeypatch, tmp_path):
    _force_block(monkeypatch, tmp_path)
    called = {"hit": False}

    def fake_scan(target):
        called["hit"] = True
        return []

    monkeypatch.setattr(nmap_tool, "scan", fake_scan, raising=False)
    out = nmap_tool.nmap_quick_scan.func("evil.test")
    assert "blocked by policy" in json.loads(out)["blocked"]
    assert called["hit"] is False
