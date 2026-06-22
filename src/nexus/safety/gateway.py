"""Pipeline de seguridad (enforce) + decorador @guard. D-001, D-002.

Orden: kill-switch -> scope -> policy/HITL -> audit. Cualquier deny -> GuardError
(tras auditar). El decorador captura GuardError y devuelve un JSON "blocked".

Nota: este módulo se llama `gateway` (no `guard`) para no colisionar con el nombre
de la función pública `guard` re-exportada en `nexus.safety.__init__`.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any, Callable, TypeVar

from nexus.safety.audit import record
from nexus.safety.hitl import confirm
from nexus.safety.killswitch import is_killed
from nexus.safety.policy import Risk, decide_hitl_required
from nexus.safety.scope import Decision, resolve_and_check

F = TypeVar("F", bound=Callable[..., str])


class GuardError(Exception):
    """La acción fue denegada por la pipeline de seguridad. core.py no corre."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _audit(audit_path: Path, *, tool: str, dec: Decision, risk: Risk, decision: str) -> None:
    record(audit_path, tool=tool, target_raw=dec.target_raw,
           target_resolved=dec.target_resolved, risk=risk,
           decision=decision, reason=dec.reason)


def enforce(
    *,
    tool_name: str,
    target: str,
    risk: Risk,
    allowlist: tuple[str, ...],
    audit_path: Path,
    kill_sentinel: Path,
) -> Decision:
    """Corre la pipeline. Audita SIEMPRE. Lanza GuardError en cualquier deny."""
    # 1. kill-switch
    if is_killed(kill_sentinel):
        dec = Decision(False, target, None, "kill-switch active")
        _audit(audit_path, tool=tool_name, dec=dec, risk=risk, decision="deny")
        raise GuardError(dec.reason)
    # 2. scope
    dec = resolve_and_check(target, allowlist)
    if not dec.allowed:
        _audit(audit_path, tool=tool_name, dec=dec, risk=risk, decision="deny")
        raise GuardError(dec.reason)
    # 3. policy / HITL
    if decide_hitl_required(risk):
        if not confirm(tool=tool_name, target=target, risk=risk):
            denied = Decision(False, dec.target_raw, dec.target_resolved, "HITL denied")
            _audit(audit_path, tool=tool_name, dec=denied, risk=risk, decision="deny")
            raise GuardError(denied.reason)
        _audit(audit_path, tool=tool_name, dec=dec, risk=risk, decision="approved")
        return dec
    # 4. audit allow
    _audit(audit_path, tool=tool_name, dec=dec, risk=risk, decision="allow")
    return dec


def _runtime_params() -> tuple[tuple[str, ...], Path, Path]:
    """Lee allowlist/audit_path/kill_sentinel del CONFIG en tiempo de llamada.

    Aislado en una función para que los tests lo puedan parchear sin tocar CONFIG.
    """
    from nexus.config import CONFIG

    return CONFIG.scope_allowlist, CONFIG.audit_path, CONFIG.kill_sentinel


def _extract_target(args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    if "target" in kwargs:
        return str(kwargs["target"])
    if "url" in kwargs:
        return str(kwargs["url"])
    if args:
        return str(args[0])
    raise TypeError("guard: la tool no expone 'target' ni 'url' como primer argumento")


def guard(risk: Risk) -> Callable[[F], F]:
    """Decorador: envuelve una @tool. Corre enforce() antes de la fn original.

    En deny devuelve un JSON 'blocked' con la misma forma que retornan las tools.
    """

    def decorator(fn: F) -> F:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> str:
            target = _extract_target(args, kwargs)
            allowlist, audit_path, kill_sentinel = _runtime_params()
            try:
                enforce(tool_name=fn.__name__, target=target, risk=risk,
                        allowlist=allowlist, audit_path=audit_path,
                        kill_sentinel=kill_sentinel)
            except GuardError as ex:
                return json.dumps(
                    {"target": target, "count": 0, "findings": [],
                     "blocked": f"blocked by policy: {ex.reason}"},
                    ensure_ascii=False,
                )
            return fn(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator
