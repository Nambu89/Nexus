#!/usr/bin/env python3
"""PostToolUse: valida formato de docs/design/*.md y plans/*.md (front-matter YAML,
>=1 Non-Goals en design docs, IDs ADR-/D- únicos). Advisory (siempre exit 0). Solo stdlib."""
import json
import re
import sys
from pathlib import Path


def validate(path: str, text: str) -> list[str]:
    issues: list[str] = []
    norm = path.replace("\\", "/")
    is_design = "/docs/design/" in norm or norm.startswith("docs/design/")
    is_plan = "/plans/" in norm or norm.startswith("plans/")
    if not (is_design or is_plan) or not norm.endswith(".md"):
        return issues
    if not text.lstrip().startswith("---"):
        issues.append("falta front-matter YAML (--- ... ---) al inicio")
    if is_design and not re.search(r"^#+\s*Non-?Goals", text, re.IGNORECASE | re.MULTILINE):
        issues.append("design doc sin sección 'Non-Goals' (>=1 requerida)")
    for label, pat in (("ADR", r"\bADR-(\d+)\b"), ("D", r"\bD-(\d+)\b")):
        ids = re.findall(pat, text)
        dups = sorted({i for i in ids if ids.count(i) > 1})
        if dups:
            issues.append(f"IDs {label}- duplicados: {dups}")
    return issues


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    fp = (payload.get("tool_input") or {}).get("file_path", "")
    if not fp.endswith(".md"):
        return 0
    p = Path(fp)
    if not p.exists():
        return 0
    issues = validate(fp, p.read_text(encoding="utf-8", errors="ignore"))
    if issues:
        print("spec_validator:\n- " + "\n- ".join(issues), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
