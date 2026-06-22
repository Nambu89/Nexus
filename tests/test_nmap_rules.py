"""Tests unitarios de `nexus.tools.nmap.rules.classify_port`.

Son puro Python, no dependen ni de nmap.exe ni del LLM. Validan que las
decisiones de severidad son consistentes con la tabla que definimos.

Ejecución:
	pytest tests/test_nmap_rules.py -v
"""

from __future__ import annotations

import pytest

from nexus.tools.nmap.rules import classify_port


# --- Puertos explícitamente en la tabla ------------------------------------

@pytest.mark.parametrize(
	"port",
	[23, 139, 445, 512, 513, 514, 3389, 5900, 2049, 1433, 3306, 5432, 6379, 11211, 27017],
)
def test_high_risk_ports(port: int) -> None:
	severity, reason = classify_port(port)
	assert severity == "high"
	assert isinstance(reason, str) and reason  # razón no vacía


@pytest.mark.parametrize("port", [21, 25, 53, 110, 143, 161, 135, 1434])
def test_medium_risk_ports(port: int) -> None:
	severity, _ = classify_port(port)
	assert severity == "medium"


@pytest.mark.parametrize("port", [22, 80, 443])
def test_info_standard_ports(port: int) -> None:
	severity, _ = classify_port(port)
	assert severity == "info"


# --- Puertos fuera de tabla -------------------------------------------------

@pytest.mark.parametrize("port", [7, 99, 555, 1023])
def test_privileged_unknown_port_is_low(port: int) -> None:
	severity, _ = classify_port(port, service_name="weird-thing")
	assert severity == "low"


@pytest.mark.parametrize("port", [1024, 4444, 8080, 12345, 65535])
def test_ephemeral_unknown_port_is_info(port: int) -> None:
	severity, _ = classify_port(port, service_name="app")
	assert severity == "info"


# --- El service_name enriquece la razón cuando no está mapeado --------------

def test_service_name_appears_in_reason_when_unmapped() -> None:
	_, reason = classify_port(4444, service_name="metasploit")
	assert "metasploit" in reason


def test_missing_service_name_uses_placeholder() -> None:
	_, reason = classify_port(4444, service_name="")
	assert "servicio no reconocido" in reason


# --- Consistencia: misma entrada → misma salida (determinismo) --------------

def test_classify_is_deterministic() -> None:
	a = classify_port(445, "microsoft-ds")
	b = classify_port(445, "microsoft-ds")
	assert a == b
