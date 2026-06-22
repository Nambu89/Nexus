"""Tools "meta" — herramientas que no escanean nada externo, sino que
operan sobre el propio estado interno de Nexus (DB de findings,
introspección, etc.).

Actualmente:
- `findings_query`: lee findings previos para que agents distintos del
  workflow Handoff compartan contexto sin pasarse payloads enormes por
  mensaje.
"""

from nexus.tools.meta.findings_query import findings_query

__all__ = ["findings_query"]
