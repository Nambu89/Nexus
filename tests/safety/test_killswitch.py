from pathlib import Path

from nexus.safety.killswitch import is_killed


def test_not_killed_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("NEXUS_KILL", raising=False)
    assert is_killed(tmp_path / "absent") is False


def test_killed_by_env(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_KILL", "1")
    assert is_killed(tmp_path / "absent") is True


def test_killed_by_sentinel_file(tmp_path, monkeypatch):
    monkeypatch.delenv("NEXUS_KILL", raising=False)
    sentinel = tmp_path / ".nexus-kill"
    sentinel.write_text("", encoding="utf-8")
    assert is_killed(sentinel) is True


def test_env_other_value_not_killed(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_KILL", "0")
    assert is_killed(tmp_path / "absent") is False
