"""Helpers comunes a las UIs Rich de Nexus.

Centraliza lo que antes estaba duplicado (o a punto de estarlo) entre
`ui/live.py` (ReconAgent single-agent) y `ui/pentest_live.py` (workflow
multi-agente de Milestone H): paleta de severidades, formateo de argumentos
de tool calls y parseo del JSON que devuelven las tools con `by_severity`.

Todos los símbolos aquí son puros (no tocan red ni DB) y son seguros para
importar desde cualquier módulo de UI sin arrastrar dependencias circulares.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

# =============================================================================
# Paleta de severidades
# =============================================================================

# Orden canónico de severidad — de más grave a menos. Se usa tanto para
# renderizar tablas/paneles (columnas en este orden) como para ordenar
# findings. No es frozen porque Counter/dict usan iteración y esto es estable.
SEVERITY_ORDER: tuple[str, ...] = ("critical", "high", "medium", "low", "info")

# Estilos Rich por severidad. Consistente con nexus/__main__.py — cualquier
# cambio aquí debería replicarse allí (TODO futuro: unificar también con
# __main__.py si acaba saliendo un tercer sitio que lo use).
SEVERITY_STYLES: dict[str, str] = {
	"critical": "bold red",
	"high": "red",
	"medium": "yellow",
	"low": "cyan",
	"info": "dim",
}


# =============================================================================
# Formateo de argumentos de tool call
# =============================================================================

# Tope de caracteres al mostrar args de una tool call. 60 cabe bien en una
# columna de Rich sin partir líneas y es suficiente para `url=http://...`.
MAX_ARGS_LEN: int = 60


def _fmt_args(arguments: Any) -> str:
	"""Formatea `arguments` de una tool call para mostrar en UI.

	- None → "".
	- dict → "key='value', key2='value2'" (repr de los valores para
	  distinguir strings de números y conservar comillas).
	- str → passthrough (asumimos que ya viene pre-formateado).
	- cualquier otro → str(...).

	Al final trunca a MAX_ARGS_LEN con '...' si se pasa.
	"""
	if arguments is None:
		return ""
	if isinstance(arguments, dict):
		pairs = [f"{k}={v!r}" for k, v in arguments.items()]
		s = ", ".join(pairs)
	elif isinstance(arguments, str):
		s = arguments
	else:
		s = str(arguments)
	return s if len(s) <= MAX_ARGS_LEN else s[: MAX_ARGS_LEN - 3] + "..."


# =============================================================================
# Parseo del output JSON de las tools
# =============================================================================


def _parse_tool_severities(result: Any) -> Counter[str]:
	"""Extrae `Counter[str]` de la clave `by_severity` del output de una tool.

	Todas las tools de Nexus devuelven un str JSON con una clave
	`by_severity: {sev: count}`. Si el parse falla, falta la clave o el tipo
	no es el esperado, devolvemos Counter vacío — la UI mostrará 0 findings
	sin petar. Esto es deliberado: si una tool devuelve basura, preferimos
	seguir pintando la UI con los datos que tenemos antes que abortar.

	Acepta tanto str (lo habitual) como dict ya parseado (para simplificar
	tests).
	"""
	if result is None:
		return Counter()
	if isinstance(result, dict):
		data: Any = result
	elif isinstance(result, str):
		try:
			data = json.loads(result)
		except (json.JSONDecodeError, ValueError):
			return Counter()
	else:
		return Counter()
	by_sev = data.get("by_severity") if isinstance(data, dict) else None
	if not isinstance(by_sev, dict):
		return Counter()
	return Counter(
		{k: int(v) for k, v in by_sev.items() if isinstance(v, (int, float))}
	)
