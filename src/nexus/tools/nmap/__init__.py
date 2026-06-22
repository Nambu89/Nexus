"""Tool de nmap en Nexus.

Pública:
- `nmap_quick_scan`: wrapper @tool invocable por el LLM.
- `scan`: función pura `target -> list[Finding]` (útil para tests y scripts).
- `classify_port`: regla determinista puerto -> severity (útil para tests).
"""

from nexus.tools.nmap.core import scan
from nexus.tools.nmap.rules import classify_port
from nexus.tools.nmap.tool import nmap_quick_scan

__all__ = ["classify_port", "nmap_quick_scan", "scan"]
