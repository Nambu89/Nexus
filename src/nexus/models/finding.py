"""Modelo de datos común para todos los findings de Nexus.

Todas las herramientas wrappers devuelven listas de `Finding` con este formato
común. Así los agentes, la DB y el reporter trabajan con un único modelo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlparse
from uuid import uuid4

Severity = Literal["critical", "high", "medium", "low", "info"]


def _now_utc() -> datetime:
	"""Factoría de timestamp timezone-aware (evita datetime.utcnow deprecated)."""
	return datetime.now(timezone.utc)


def normalize_target(target: str) -> str:
	"""Canonicaliza un target para que distintas tools produzcan el mismo valor.

	Reglas:
	- Si tiene esquema (`://`): lowercase de scheme y netloc, strip del
	  trailing slash en el path, se preservan query y fragment si existieran.
	- Si no tiene esquema (host/IP puro): lowercase y strip del trailing slash.
	- Cadena vacía se devuelve tal cual (no se inventa nada).

	Ejemplos:
		>>> normalize_target("http://127.0.0.1:3000/")
		'http://127.0.0.1:3000'
		>>> normalize_target("HTTPS://Example.COM/admin/")
		'https://example.com/admin'
		>>> normalize_target("127.0.0.1")
		'127.0.0.1'
		>>> normalize_target("127.0.0.1/")
		'127.0.0.1'
	"""
	if not target:
		return target
	if "://" not in target:
		return target.lower().rstrip("/")
	parsed = urlparse(target)
	scheme = parsed.scheme.lower()
	netloc = parsed.netloc.lower()
	path = parsed.path.rstrip("/")
	base = f"{scheme}://{netloc}{path}"
	if parsed.query:
		base += f"?{parsed.query}"
	if parsed.fragment:
		base += f"#{parsed.fragment}"
	return base


@dataclass
class Finding:
	"""Un hallazgo de seguridad normalizado.

	Attributes:
		tool: herramienta que produjo el hallazgo (p. ej. "nmap", "nuclei").
		category: categoría libre (p. ej. "network", "web", "sca").
		severity: crítico / alto / medio / bajo / informativo.
		title: resumen corto de una línea.
		description: descripción larga legible.
		target: host, URL o identificador del objetivo.
		id: UUID v4 auto-generado.
		cvss: puntuación CVSS v3 si aplica (0.0 - 10.0).
		evidence: texto con prueba (request/response, snippet, etc.).
		owasp_ref: lista de referencias OWASP (p. ej. ["A03:2021"]).
		remediation: recomendación de mitigación.
		timestamp: UTC, timezone-aware.
		raw_output: dict con la salida cruda del wrapper (opcional).
	"""

	tool: str
	category: str
	severity: Severity
	title: str
	description: str
	target: str
	id: str = field(default_factory=lambda: str(uuid4()))
	cvss: float | None = None
	evidence: str = ""
	owasp_ref: list[str] = field(default_factory=list)
	remediation: str = ""
	timestamp: datetime = field(default_factory=_now_utc)
	raw_output: dict = field(default_factory=dict)

	def __post_init__(self) -> None:
		"""Aplica `normalize_target` al construir, para que la DB sea consistente."""
		self.target = normalize_target(self.target)

	def to_dict(self) -> dict:
		"""Serializa a dict JSON-friendly (sin `raw_output` por peso)."""
		return {
			"id": self.id,
			"tool": self.tool,
			"category": self.category,
			"severity": self.severity,
			"cvss": self.cvss,
			"title": self.title,
			"description": self.description,
			"evidence": self.evidence,
			"target": self.target,
			"owasp_ref": self.owasp_ref,
			"remediation": self.remediation,
			"timestamp": self.timestamp.isoformat(),
		}
