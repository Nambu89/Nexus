"""Tests de `nexus.tools.nmap.core.scan`.

Usamos monkeypatch para reemplazar `nmap.PortScanner` por un doble que
devuelve datos controlados. Así no dependemos de nmap.exe ni de que haya
puertos reales abiertos en la máquina de CI/dev.

Ejecución:
	pytest tests/test_nmap_core.py -v
"""

from __future__ import annotations

from typing import Any

import pytest

from nexus.tools.nmap import core


# --- Fake PortScanner -------------------------------------------------------

class _FakeHost:
	"""Imita la interfaz que `core.scan` usa de scanner[host]."""

	def __init__(self, data: dict[str, dict[int, dict]]):
		self._data = data

	def all_protocols(self) -> list[str]:
		return list(self._data.keys())

	def __getitem__(self, proto: str) -> dict[int, dict]:
		return self._data[proto]


class _FakePortScanner:
	"""Imita `nmap.PortScanner` para test."""

	def __init__(self, hosts_data: dict[str, dict[str, dict[int, dict]]]):
		self._hosts = hosts_data

	def scan(self, **kwargs: Any) -> None:
		# No-op: los datos ya están cargados por el test.
		return None

	def all_hosts(self) -> list[str]:
		return list(self._hosts.keys())

	def __getitem__(self, host: str) -> _FakeHost:
		return _FakeHost(self._hosts[host])


def _patch_scanner(monkeypatch: pytest.MonkeyPatch, hosts_data: dict) -> None:
	"""Sustituye `nmap.PortScanner` por uno que devuelve `hosts_data`."""

	def _factory() -> _FakePortScanner:
		return _FakePortScanner(hosts_data)

	monkeypatch.setattr(core.nmap, "PortScanner", _factory)


# --- Tests ------------------------------------------------------------------

def test_scan_generates_finding_per_open_port(monkeypatch):
	_patch_scanner(
		monkeypatch,
		{
			"127.0.0.1": {
				"tcp": {
					80: {"state": "open", "name": "http", "product": "nginx", "version": "1.21"},
					445: {"state": "open", "name": "microsoft-ds", "product": "Samba", "version": "4.13"},
				}
			}
		},
	)

	findings = core.scan("127.0.0.1")
	assert len(findings) == 2
	ports = {f.raw_output["port"] for f in findings}
	assert ports == {80, 445}


def test_scan_skips_non_open_ports(monkeypatch):
	_patch_scanner(
		monkeypatch,
		{
			"127.0.0.1": {
				"tcp": {
					22: {"state": "filtered", "name": "ssh", "product": "", "version": ""},
					443: {"state": "closed", "name": "https", "product": "", "version": ""},
				}
			}
		},
	)

	assert core.scan("127.0.0.1") == []


def test_scan_populates_all_finding_fields(monkeypatch):
	_patch_scanner(
		monkeypatch,
		{
			"127.0.0.1": {
				"tcp": {
					445: {
						"state": "open",
						"name": "microsoft-ds",
						"product": "Samba",
						"version": "4.13",
					}
				}
			}
		},
	)

	f = core.scan("127.0.0.1")[0]
	assert f.tool == "nmap"
	assert f.category == "network"
	assert f.severity == "high"  # SMB → high, determinista
	assert f.target == "127.0.0.1"
	assert "445" in f.title
	assert "microsoft-ds" in f.title
	assert "Samba" in f.description
	assert "microsoft-ds" in f.evidence
	assert f.raw_output == {
		"host": "127.0.0.1",
		"port": 445,
		"proto": "tcp",
		"state": "open",
		"name": "microsoft-ds",
		"product": "Samba",
		"version": "4.13",
	}


def test_scan_works_without_service_info(monkeypatch):
	"""Si nmap no detecta servicio (-sV sin banner), el finding sigue siendo válido."""
	_patch_scanner(
		monkeypatch,
		{
			"127.0.0.1": {
				"tcp": {
					4444: {"state": "open", "name": "", "product": "", "version": ""},
				}
			}
		},
	)
	f = core.scan("127.0.0.1")[0]
	assert f.severity == "info"  # efímero no mapeado
	assert "4444" in f.title


def test_scan_with_empty_hosts_returns_empty(monkeypatch):
	_patch_scanner(monkeypatch, {})
	assert core.scan("10.0.0.99") == []


def test_scan_handles_multiple_hosts(monkeypatch):
	"""Si nmap devuelve varios hosts, el finding se asocia al host correcto."""
	_patch_scanner(
		monkeypatch,
		{
			"10.0.0.1": {
				"tcp": {
					22: {"state": "open", "name": "ssh", "product": "", "version": ""},
				}
			},
			"10.0.0.2": {
				"tcp": {
					3389: {"state": "open", "name": "ms-wbt-server", "product": "", "version": ""},
				}
			},
		},
	)

	findings = core.scan("10.0.0.0/30")
	by_target = {f.target: f for f in findings}
	assert set(by_target) == {"10.0.0.1", "10.0.0.2"}
	assert by_target["10.0.0.1"].severity == "info"  # SSH
	assert by_target["10.0.0.2"].severity == "high"  # RDP
