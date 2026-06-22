"""Niveles de riesgo de una acción de pentest y la regla de HITL."""
from __future__ import annotations

from enum import IntEnum


class Risk(IntEnum):
    """Severidad creciente de una acción. HITL solo para EXPLOIT (D-004)."""

    RECON = 1    # solo lectura: nmap, http GET, dir enum
    ACTIVE = 2   # probes de detección no-destructivos: sqli/xss/ssti detection
    EXPLOIT = 3  # state-changing / write / explotación real -> HITL obligatorio


def decide_hitl_required(risk: Risk) -> bool:
    """True si la acción exige aprobación humana (solo EXPLOIT)."""
    return risk is Risk.EXPLOIT
