"""Payloads de command_injection: separadores + marcador benigno (echo/sleep)."""
from __future__ import annotations

import secrets

# Separadores de comando shell. Cada uno se prueba in-band y blind.
SEPARATORS: list[str] = [";", "|", "&&", "&", "$(", "`"]


# Aritmética que solo un SHELL resuelve. Una app que refleja el input NO puede
# producir el producto, así distinguimos ejecución real de simple reflexión.
_ARITH = (6, 7)  # $((6*7)) -> 42


def new_token() -> str:
    return "CMDI" + secrets.token_hex(3)


def render_inband(sep: str, token: str) -> str:
    """Payload `echo <token>$((6*7))`: un shell produce `<token>42`."""
    a, b = _ARITH
    expr = f"{token}$(({a}*{b}))"
    if sep == "$(":
        return f"$(echo {expr})"
    if sep == "`":
        return f"`echo {expr}`"
    return f"{sep} echo {expr}"


def expected_marker(token: str) -> str:
    """Lo que aparece en la respuesta SOLO si el shell evaluó la aritmética."""
    a, b = _ARITH
    return f"{token}{a * b}"


def render_blind(sep: str, n: int) -> str:
    """Construye un payload que ejecuta `sleep <n>` tras el separador."""
    if sep == "$(":
        return f"$(sleep {n})"
    if sep == "`":
        return f"`sleep {n}`"
    return f"{sep} sleep {n}"
