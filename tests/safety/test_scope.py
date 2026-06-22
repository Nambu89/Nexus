import socket

import pytest

from nexus.safety.scope import Decision, parse_target, resolve_and_check

LAB = ("127.0.0.1", "127.0.0.1:3000", "10.0.0.0/24")


def _fake_getaddrinfo(ip):
    # Mimics socket.getaddrinfo returning one IPv4 record resolving to `ip`.
    return lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]


def test_parse_host_only():
    assert parse_target("127.0.0.1") == ("127.0.0.1", None)


def test_parse_host_port():
    assert parse_target("127.0.0.1:3000") == ("127.0.0.1", 3000)


def test_parse_url():
    assert parse_target("http://127.0.0.1:8081/admin") == ("127.0.0.1", 8081)


def test_parse_url_no_port():
    assert parse_target("http://localhost/x") == ("localhost", None)


def test_empty_allowlist_denies(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("127.0.0.1"))
    d = resolve_and_check("127.0.0.1:3000", ())
    assert d.allowed is False
    assert "empty allowlist" in d.reason


def test_host_only_entry_matches_any_port(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("127.0.0.1"))
    d = resolve_and_check("http://127.0.0.1:9999/x", ("127.0.0.1",))
    assert d.allowed is True
    assert d.target_resolved == "127.0.0.1:9999"


def test_host_port_entry_is_strict(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("127.0.0.1"))
    allowed = resolve_and_check("127.0.0.1:3000", ("127.0.0.1:3000",))
    assert allowed.allowed is True
    blocked = resolve_and_check("127.0.0.1:5432", ("127.0.0.1:3000",))
    assert blocked.allowed is False


def test_cidr_membership(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("10.0.0.5"))
    d = resolve_and_check("internal.test:80", ("10.0.0.0/24",))
    assert d.allowed is True


def test_resolves_outside_allowlist_denies(monkeypatch):
    # hostname resolves to a non-lab IP -> deny (anti DNS-rebinding).
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("8.8.8.8"))
    d = resolve_and_check("evil.test:3000", LAB)
    assert d.allowed is False
    assert d.target_resolved == "8.8.8.8:3000"


def test_dns_failure_denies(monkeypatch):
    def boom(*a, **k):
        raise socket.gaierror("name resolution failed")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    d = resolve_and_check("nonexistent.test", LAB)
    assert d.allowed is False
    assert d.target_resolved is None
    assert "dns" in d.reason.lower()
