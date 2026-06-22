"""Reporting — persistencia y formateo de reportes de pentest.

De momento sólo exponemos `write_report` para volcar el markdown generado
por ReportAgent al disco. Milestone F añadirá renderers más ricos (PDF,
HTML plantillado, gráficas).
"""

from nexus.reporting.writer import (
	build_report_filename,
	write_report,
)

__all__ = [
	"build_report_filename",
	"write_report",
]
