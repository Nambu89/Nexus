"""Configuración global de Nexus leída de variables de entorno.

Carga automáticamente `.env` si existe en la raíz del proyecto.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Carga .env situado en la raíz del proyecto (si existe).
# `load_dotenv()` sin argumentos busca hacia arriba desde el cwd.
load_dotenv()


@dataclass(frozen=True)
class Config:
	"""Configuración inmutable leída de variables de entorno.

	Las variables de entorno son la fuente de verdad. Los valores por defecto
	son sensatos para un lab local recién levantado.
	"""

	# --- Ollama -----------------------------------------------------------
	ollama_host: str = os.getenv("OLLAMA_HOST", "http://localhost:11434")
	# Defaults alineados con Fase 0 cerrada: qwen3:8b (tool-capable nativo)
	# como primary, llama3.1 abliterated con tools como fallback uncensored.
	ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen3:8b")
	ollama_model_fallback: str = os.getenv(
		"OLLAMA_MODEL_FALLBACK",
		"mannix/llama3.1-8b-abliterated:tools-iq3_s",
	)

	# --- Targets del lab --------------------------------------------------
	juice_shop_url: str = os.getenv("NEXUS_JUICE_SHOP_URL", "http://127.0.0.1:3000")
	dvwa_url: str = os.getenv("NEXUS_DVWA_URL", "http://127.0.0.1:8081")
	webgoat_url: str = os.getenv("NEXUS_WEBGOAT_URL", "http://127.0.0.1:8082")
	dvna_url: str = os.getenv("NEXUS_DVNA_URL", "http://127.0.0.1:9091")

	# --- Persistencia -----------------------------------------------------
	db_path: Path = Path(os.getenv("NEXUS_DB_PATH", "./findings.db"))

	# --- Safety policy-gateway (D-003/D-006/D-007) -----------------------
	# Allowlist de scope (default-deny). CSV de host / CIDR / host:port.
	scope_allowlist: tuple[str, ...] = tuple(
		os.getenv(
			"NEXUS_SCOPE_ALLOWLIST",
			"127.0.0.1,localhost,127.0.0.1:3000,127.0.0.1:8081,127.0.0.1:8082,127.0.0.1:9091",
		).split(",")
	)
	# Audit trail JSONL append-only.
	audit_path: Path = Path(os.getenv("NEXUS_AUDIT_PATH", "./audit.log"))
	# Sentinel del kill-switch (su sola existencia -> deny-all).
	kill_sentinel: Path = Path(os.getenv("NEXUS_KILL_SENTINEL", ".nexus-kill"))


# Instancia singleton que se importa desde el resto del proyecto.
CONFIG = Config()
