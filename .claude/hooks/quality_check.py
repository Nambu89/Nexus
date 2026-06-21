#!/usr/bin/env python3
"""PostToolUse: tras editar un .py bajo src/, corre ruff y mypy sobre él y muestra
issues (advisory, siempre exit 0). Si las herramientas no están instaladas, calla."""
import json
import shutil
import subprocess
import sys
from pathlib import Path


def lint(path: Path) -> str:
    out = []
    for tool, args in (("ruff", ["check", str(path)]), ("mypy", [str(path)])):
        if shutil.which(tool) is None:
            continue
        try:
            r = subprocess.run([tool, *args], capture_output=True, text=True, timeout=45)
        except (subprocess.TimeoutExpired, OSError):
            continue
        if r.returncode != 0:
            out.append(f"--- {tool} ---\n{(r.stdout or r.stderr).strip()}")
    return "\n".join(out)


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    fp = (payload.get("tool_input") or {}).get("file_path", "")
    if not fp.endswith(".py"):
        return 0
    norm = fp.replace("\\", "/")
    if "/src/" not in norm and not norm.startswith("src/"):
        return 0
    p = Path(fp)
    if not p.exists():
        return 0
    issues = lint(p)
    if issues:
        print(f"quality_check: issues en {p.name}:\n{issues}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
