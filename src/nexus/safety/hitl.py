"""HITL: prompt CLI interactivo per-action. No-tty -> deny (D-005)."""
from __future__ import annotations

import sys

from nexus.safety.policy import Risk


def confirm(*, tool: str, target: str, risk: Risk) -> bool:
    """Pide aprobación humana en terminal. Default deny; no-tty -> deny."""
    if not sys.stdin.isatty():
        return False
    prompt = (
        f"\n[HITL] Acción intrusiva ({risk.name}) de '{tool}' contra '{target}'.\n"
        f"¿Autorizar? [y/N]: "
    )
    answer = input(prompt).strip().lower()
    return answer in {"y", "yes"}
