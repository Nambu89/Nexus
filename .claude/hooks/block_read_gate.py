#!/usr/bin/env python3
"""PreToolUse defensa-en-profundidad: con un marcador de sesión read-only activo,
deniega tools mutadores (Write/Edit/MultiEdit/NotebookEdit). El guard PRIMARIO es el
`tools:` del frontmatter de cada agente read-only; este hook es belt-and-suspenders
para sesiones read-only manuales. Activar con env NEXUS_READONLY=1 o creando
`.claude/.readonly`. Solo stdlib."""
import json
import os
import sys
from pathlib import Path

MUTATING_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
_MARKER = Path(__file__).resolve().parent.parent / ".readonly"


def is_readonly() -> bool:
    return os.environ.get("NEXUS_READONLY") == "1" or _MARKER.exists()


def decide(tool_name: str, readonly: bool) -> tuple[bool, str]:
    if readonly and tool_name in MUTATING_TOOLS:
        return False, (
            f"block_read_gate: sesión read-only activa; '{tool_name}' bloqueado. "
            f"Quita NEXUS_READONLY / .claude/.readonly para mutar."
        )
    return True, ""


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    allowed, reason = decide(payload.get("tool_name", ""), is_readonly())
    if not allowed:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
