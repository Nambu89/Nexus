"""Tests del modelo `Finding` y de `normalize_target`.

Objetivo: verificar que la normalización de targets es idempotente, no rompe
casos-borde y se aplica automáticamente al construir un Finding.

Ejecución:
	pytest tests/test_finding.py -v
"""

from __future__ import annotations

import pytest

from nexus.models.finding import Finding, normalize_target


# =============================================================================
# normalize_target()
# =============================================================================

class TestNormalizeTargetURLs:
	"""Casos con URL (con esquema)."""

	def test_trailing_slash_stripped(self) -> None:
		assert normalize_target("http://127.0.0.1:3000/") == "http://127.0.0.1:3000"

	def test_no_trailing_slash_unchanged(self) -> None:
		assert normalize_target("http://127.0.0.1:3000") == "http://127.0.0.1:3000"

	def test_path_trailing_slash_stripped(self) -> None:
		assert (
			normalize_target("http://127.0.0.1:3000/admin/")
			== "http://127.0.0.1:3000/admin"
		)

	def test_scheme_lowered(self) -> None:
		assert normalize_target("HTTP://x") == "http://x"
		assert normalize_target("HTTPS://x") == "https://x"

	def test_netloc_lowered(self) -> None:
		assert (
			normalize_target("http://Example.COM/Path")
			== "http://example.com/Path"
		)

	def test_preserves_query(self) -> None:
		assert normalize_target("http://x/a?foo=1") == "http://x/a?foo=1"

	def test_preserves_fragment(self) -> None:
		assert normalize_target("http://x/a#top") == "http://x/a#top"

	def test_preserves_query_and_fragment_together(self) -> None:
		assert (
			normalize_target("http://x/a?foo=1#top")
			== "http://x/a?foo=1#top"
		)

	def test_port_preserved(self) -> None:
		assert (
			normalize_target("http://127.0.0.1:8080/")
			== "http://127.0.0.1:8080"
		)


class TestNormalizeTargetHosts:
	"""Casos con host/IP puro (sin esquema)."""

	def test_ip_unchanged(self) -> None:
		assert normalize_target("127.0.0.1") == "127.0.0.1"

	def test_ip_trailing_slash_stripped(self) -> None:
		assert normalize_target("127.0.0.1/") == "127.0.0.1"

	def test_hostname_lowered(self) -> None:
		assert normalize_target("Example.LOCAL") == "example.local"

	def test_hostname_trailing_slash_stripped(self) -> None:
		assert normalize_target("Example.LOCAL/") == "example.local"


class TestNormalizeTargetEdgeCases:
	"""Casos borde que no deben romper."""

	def test_empty_string(self) -> None:
		assert normalize_target("") == ""

	def test_idempotent(self) -> None:
		"""Aplicar dos veces da el mismo resultado (estable)."""
		cases = [
			"http://127.0.0.1:3000/",
			"HTTPS://Example.COM/admin/",
			"127.0.0.1/",
			"",
		]
		for c in cases:
			once = normalize_target(c)
			twice = normalize_target(once)
			assert once == twice, f"No idempotente para {c!r}: {once!r} vs {twice!r}"


# =============================================================================
# Finding auto-normalizes on construction
# =============================================================================

def _mk(target: str) -> Finding:
	"""Helper: Finding mínimo con el target pasado."""
	return Finding(
		tool="t", category="c", severity="info",
		title="x", description="d",
		target=target,
		evidence="ev",
	)


class TestFindingAutoNormalization:
	"""`__post_init__` aplica normalize_target al construir."""

	def test_finding_strips_trailing_slash(self) -> None:
		assert _mk("http://127.0.0.1:3000/").target == "http://127.0.0.1:3000"

	def test_finding_lowers_scheme(self) -> None:
		assert _mk("HTTPS://x").target == "https://x"

	def test_finding_lowers_netloc(self) -> None:
		assert _mk("http://Example.COM/").target == "http://example.com"

	def test_finding_host_only_stripped(self) -> None:
		assert _mk("127.0.0.1/").target == "127.0.0.1"

	def test_finding_empty_target_stays_empty(self) -> None:
		assert _mk("").target == ""

	def test_findings_equal_after_normalization(self) -> None:
		"""Dos Findings construidos con variantes del mismo target coinciden."""
		f1 = _mk("http://127.0.0.1:3000/")
		f2 = _mk("http://127.0.0.1:3000")
		assert f1.target == f2.target

	def test_to_dict_uses_normalized_target(self) -> None:
		d = _mk("HTTPS://Example.COM/admin/").to_dict()
		assert d["target"] == "https://example.com/admin"
