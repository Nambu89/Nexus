#!/usr/bin/env python3
"""PreToolUse advisory: avisa de usar el workflow PM/RPI cuando se edita código de
producto en src/ sin plan activo. NO bloqueante (siempre exit 0). Solo stdlib."""
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent.parent
_PLANS_DIR = _ROOT / "plans"


def has_active_plan() -> bool:
    return _PLANS_DIR.is_dir() and any(_PLANS_DIR.glob("[0-9]*.md"))


def message_for(path: str) -> str:
    norm = path.replace("\\", "/")
    if ("/src/" in norm or norm.startswith("src/")) and not has_active_plan():
        return ("workflow_guard: editando código de producto sin plan en plans/. "
                "Considera /pm → /design → /check-plan antes de implementar.")
    return ""


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    path = (payload.get("tool_input") or {}).get("file_path", "")
    msg = message_for(path)
    if msg:
        print(msg, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
