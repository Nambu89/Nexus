"""Tool sqli_probe en Nexus — detección de SQL Injection.

Pública:
- `sqli_probe`: wrapper @tool invocable por el LLM.
- `probe`: función pura `(url, method, body, params, ...) -> list[Finding]`
  (útil para tests y scripts de validación manual).

USO SÓLO EN LAB AISLADO (127.0.0.1).
"""

from nexus.tools.sqli_probe.core import probe
from nexus.tools.sqli_probe.tool import sqli_probe

__all__ = ["probe", "sqli_probe"]
