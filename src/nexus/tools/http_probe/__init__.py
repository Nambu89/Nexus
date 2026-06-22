"""Tool HTTP probe en Nexus.

Pública:
- `http_probe`: wrapper @tool invocable por el LLM.
- `probe`: función pura `url -> list[Finding]` (útil para tests y scripts).
"""

from nexus.tools.http_probe.core import probe
from nexus.tools.http_probe.tool import http_probe

__all__ = ["http_probe", "probe"]
