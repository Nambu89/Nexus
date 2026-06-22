"""Reglas puras de xss_probe. Sin red, sin DB."""
from __future__ import annotations

import html
from dataclasses import dataclass


@dataclass(frozen=True)
class ResponseSnapshot:
    status: int
    length: int
    elapsed_seconds: float
    body: str


def classify_reflection(body: str, payload: str) -> str:
    """'unescaped' si el payload aparece crudo; 'escaped' si solo su forma
    HTML-encoded aparece; 'absent' si no aparece."""
    if payload in body:
        return "unescaped"
    if html.escape(payload) in body:
        return "escaped"
    return "absent"
