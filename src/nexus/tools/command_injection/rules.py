"""Reglas puras de command_injection. Sin red, sin DB."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ResponseSnapshot:
    status: int
    length: int
    elapsed_seconds: float
    body: str


def detect_inband(body: str, expected: str) -> bool:
    """True si el MARCADOR COMPUTADO (token+producto, p.ej. 'CMDIab42') aparece.

    Recibe `expected = payloads.expected_marker(token)`, NO el token solo: una app
    que se limita a reflejar el input devuelve `<token>$((6*7))` (literal), no el
    producto `<token>42`, así que la simple reflexión NO dispara (evita falso
    positivo de RCE)."""
    return expected in body


def detect_blind(baseline: ResponseSnapshot, timed: ResponseSnapshot,
                 *, threshold_seconds: float) -> bool:
    """True si el sleep inyectado tardó > umbral con baseline rápido (<1s)."""
    if baseline.elapsed_seconds >= 1.0:
        return False
    return timed.elapsed_seconds >= threshold_seconds
