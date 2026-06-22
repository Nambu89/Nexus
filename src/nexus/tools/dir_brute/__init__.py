"""Tool dir_brute en Nexus.

Pública:
- `dir_brute`: wrapper @tool invocable por el LLM.
- `brute`: función pura `base_url -> list[Finding]` (útil para tests y scripts).
- `DEFAULT_WORDLIST`: wordlist embebida por defecto.
"""

from nexus.tools.dir_brute.core import brute
from nexus.tools.dir_brute.tool import dir_brute
from nexus.tools.dir_brute.wordlist import DEFAULT_WORDLIST

__all__ = ["dir_brute", "brute", "DEFAULT_WORDLIST"]
