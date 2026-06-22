"""Payloads de xss_probe: un marcador único por ejecución reflejado en 3 contextos."""
from __future__ import annotations

import secrets

# (nombre_contexto, plantilla con {marker}). Cada plantilla incluye caracteres
# que una app segura escaparía; si sobreviven crudos => XSS reflejado.
XSS_CONTEXTS: list[tuple[str, str]] = [
    ("raw_html", "<{marker}>"),
    ("attribute", '"{marker}"'),
    ("script", "';{marker};'"),
]


def new_marker() -> str:
    """Marcador único alfanumérico (sin caracteres especiales propios)."""
    return "nxss" + secrets.token_hex(4)


def render_payload(template: str, marker: str) -> str:
    return template.format(marker=marker)
