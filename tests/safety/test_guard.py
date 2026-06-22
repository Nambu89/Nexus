import json

import pytest

import nexus.safety.gateway as g
from nexus.safety.gateway import GuardError, enforce, guard
from nexus.safety.policy import Risk
from nexus.safety.scope import Decision

LAB = ("127.0.0.1", "127.0.0.1:3000")


@pytest.fixture
def patched(monkeypatch, tmp_path):
    """Patch the pipeline collaborators inside guard's namespace."""
    calls = {"audit": []}
    monkeypatch.setattr(g, "is_killed", lambda sentinel=None: False)
    monkeypatch.setattr(g, "resolve_and_check",
                        lambda t, a: Decision(True, t, "127.0.0.1:3000", "ok"))
    monkeypatch.setattr(g, "confirm", lambda **k: True)
    monkeypatch.setattr(g, "record",
                        lambda path, **kw: calls["audit"].append(kw))
    return calls, tmp_path


def _enforce(tmp, risk=Risk.RECON):
    return enforce(tool_name="t", target="127.0.0.1:3000", risk=risk,
                   allowlist=LAB, audit_path=tmp / "a.log",
                   kill_sentinel=tmp / ".nexus-kill")


def test_enforce_allows_recon_no_hitl(patched):
    calls, tmp = patched
    d = _enforce(tmp, Risk.RECON)
    assert d.allowed is True
    assert calls["audit"][-1]["decision"] == "allow"


def test_enforce_killswitch_denies(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "is_killed", lambda sentinel=None: True)
    with pytest.raises(GuardError):
        _enforce(tmp)
    assert calls["audit"][-1]["decision"] == "deny"
    assert "kill" in calls["audit"][-1]["reason"].lower()


def test_enforce_scope_deny_raises(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "resolve_and_check",
                        lambda t, a: Decision(False, t, "8.8.8.8:3000", "not in allowlist"))
    with pytest.raises(GuardError):
        _enforce(tmp)
    assert calls["audit"][-1]["decision"] == "deny"


def test_enforce_exploit_hitl_yes_approved(patched):
    calls, tmp = patched
    d = _enforce(tmp, Risk.EXPLOIT)
    assert d.allowed is True
    assert calls["audit"][-1]["decision"] == "approved"


def test_enforce_exploit_hitl_no_denies(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "confirm", lambda **k: False)
    with pytest.raises(GuardError):
        _enforce(tmp, Risk.EXPLOIT)
    assert calls["audit"][-1]["decision"] == "deny"


def test_decorator_blocks_returns_json(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "resolve_and_check",
                        lambda t, a: Decision(False, t, None, "dns failure"))
    monkeypatch.setattr(g, "_runtime_params",
                        lambda: (LAB, tmp / "a.log", tmp / ".nexus-kill"))

    @guard(risk=Risk.RECON)
    def fake_tool(url: str) -> str:
        return json.dumps({"ran": True})

    out = fake_tool("http://evil.test/x")
    payload = json.loads(out)
    assert payload["blocked"].startswith("blocked by policy")
    assert payload["count"] == 0
    assert payload["findings"] == []


def test_decorator_allows_calls_fn(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "_runtime_params",
                        lambda: (LAB, tmp / "a.log", tmp / ".nexus-kill"))

    @guard(risk=Risk.RECON)
    def fake_tool(url: str) -> str:
        return json.dumps({"ran": True})

    assert json.loads(fake_tool("127.0.0.1:3000"))["ran"] is True


def test_decorator_preserves_signature():
    import inspect

    @guard(risk=Risk.RECON)
    def fake_tool(url: str) -> str:
        return "x"

    sig = inspect.signature(fake_tool)
    assert list(sig.parameters) == ["url"]
