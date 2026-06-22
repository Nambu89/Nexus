from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _restore_config_module():
    """Restaura nexus.config a defaults limpios tras cada test que lo recarga,
    para no contaminar CONFIG.scope_allowlist de tests posteriores (el gateway lo lee)."""
    yield
    import importlib
    import os

    import nexus.config
    for var in ("NEXUS_SCOPE_ALLOWLIST", "NEXUS_AUDIT_PATH", "NEXUS_KILL_SENTINEL"):
        os.environ.pop(var, None)
    importlib.reload(nexus.config)


def test_public_api():
    from nexus.safety import GuardError, Risk, guard
    assert Risk.EXPLOIT.name == "EXPLOIT"
    assert callable(guard)
    assert issubclass(GuardError, Exception)


def test_config_defaults(monkeypatch):
    for var in ("NEXUS_SCOPE_ALLOWLIST", "NEXUS_AUDIT_PATH", "NEXUS_KILL_SENTINEL"):
        monkeypatch.delenv(var, raising=False)
    import importlib

    import nexus.config as cfg
    importlib.reload(cfg)
    c = cfg.Config()
    assert "127.0.0.1" in c.scope_allowlist
    assert "127.0.0.1:3000" in c.scope_allowlist
    assert isinstance(c.audit_path, Path)
    assert isinstance(c.kill_sentinel, Path)
    assert c.kill_sentinel.name == ".nexus-kill"


def test_config_allowlist_from_env(monkeypatch):
    monkeypatch.setenv("NEXUS_SCOPE_ALLOWLIST", "10.0.0.1,10.0.0.2:80")
    import importlib

    import nexus.config as cfg
    importlib.reload(cfg)
    c = cfg.Config()
    assert c.scope_allowlist == ("10.0.0.1", "10.0.0.2:80")
