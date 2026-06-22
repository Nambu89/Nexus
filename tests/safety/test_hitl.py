import sys

from nexus.safety.hitl import confirm
from nexus.safety.policy import Risk


def test_non_tty_denies(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert confirm(tool="exploit_x", target="127.0.0.1:3000", risk=Risk.EXPLOIT) is False


def test_tty_yes_approves(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "y")
    assert confirm(tool="exploit_x", target="127.0.0.1:3000", risk=Risk.EXPLOIT) is True


def test_tty_empty_denies(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "")
    assert confirm(tool="exploit_x", target="127.0.0.1:3000", risk=Risk.EXPLOIT) is False


def test_tty_no_denies(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "n")
    assert confirm(tool="exploit_x", target="127.0.0.1:3000", risk=Risk.EXPLOIT) is False
