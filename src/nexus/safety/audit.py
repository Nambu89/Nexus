"""Audit trail append-only en JSONL (D-006). Una línea JSON por decisión."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from nexus.safety.policy import Risk


def record(
    path: Path,
    *,
    tool: str,
    target_raw: str,
    target_resolved: str | None,
    risk: Risk,
    decision: str,
    reason: str,
) -> None:
    """Añade una línea JSON al audit log. Crea el fichero si no existe."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tool": tool,
        "target_raw": target_raw,
        "target_resolved": target_resolved,
        "risk": risk.name,
        "decision": decision,
        "reason": reason,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
