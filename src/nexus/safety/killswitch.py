"""Kill-switch global: env NEXUS_KILL=1 o existencia de un fichero sentinel."""
from __future__ import annotations

import os
from pathlib import Path


def is_killed(sentinel: Path | None = None) -> bool:
    """True si el kill-switch está activo (deny-all). D-007."""
    if os.getenv("NEXUS_KILL") == "1":
        return True
    return sentinel is not None and sentinel.exists()
