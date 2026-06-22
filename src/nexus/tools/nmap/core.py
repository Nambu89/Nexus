"""Lógica pura de escaneo nmap: target → list[Finding].

Este módulo NO sabe nada de Agent Framework ni de la DB. Sólo:
  1. Ejecuta nmap contra el target.
  2. Parsea la salida usando python-nmap.
  3. Aplica las reglas de `rules.py` para asignar severidad.
  4. Devuelve findings normalizados.

El wrapper que los agentes ven vive en `tool.py` y se encarga de la
serialización a JSON y de la persistencia.
"""

from __future__ import annotations

import nmap

from nexus.models.finding import Finding
from nexus.tools.nmap.rules import classify_port


def scan(
	target: str,
	ports: list[int] | None = None,
	*,
	timing: str = "T4",
) -> list[Finding]:
	"""Escanea puertos TCP del target y devuelve findings.

	Args:
		target: hostname o IP (p. ej. "127.0.0.1" o "nexus-juice-shop").
		ports: lista explícita de puertos a escanear. Si es None, usa `-F`
			(top-100 puertos más comunes según nmap).
		timing: template de timing nmap (`T0`-`T5`). Default `T4` (agresivo,
			válido en lab local; para targets remotos legítimos bajar a T3).

	Returns:
		`list[Finding]` con un finding por cada puerto abierto encontrado.
		Puertos `closed` / `filtered` se descartan (no son accionables).
	"""
	scanner = nmap.PortScanner()
	if ports:
		ports_arg = ",".join(str(p) for p in ports)
		scanner.scan(hosts=target, ports=ports_arg, arguments=f"-sV -{timing}")
	else:
		scanner.scan(hosts=target, arguments=f"-F -sV -{timing}")

	findings: list[Finding] = []
	for host in scanner.all_hosts():
		host_info = scanner[host]
		for proto in host_info.all_protocols():
			for port in sorted(host_info[proto].keys()):
				svc = host_info[proto][port]
				if svc.get("state") != "open":
					continue
				findings.append(_build_finding(host, proto, port, svc))
	return findings


def _build_finding(host: str, proto: str, port: int, svc: dict) -> Finding:
	"""Traduce una entrada de nmap (host, proto, port, svc dict) a un Finding."""
	service_name = svc.get("name", "") or ""
	product = svc.get("product", "") or ""
	version = svc.get("version", "") or ""

	severity, reason = classify_port(port, service_name)

	banner = " ".join(p for p in (product, version) if p)
	if service_name:
		title = f"Puerto {port}/{proto} abierto ({service_name})"
	else:
		title = f"Puerto {port}/{proto} abierto"
	description = (
		f"Puerto {port}/{proto} abierto en {host}. "
		f"Servicio detectado: {service_name or 'desconocido'}"
	)
	if banner:
		description += f" ({banner})"
	description += f". {reason}."
	# Evidence: reproduce la línea que nmap imprimiría en su report.
	evidence_line = f"{port}/{proto} open {service_name}".strip()
	if banner:
		evidence_line = f"{evidence_line} {banner}"
	evidence = f"nmap scan report for {host}\n{evidence_line}"

	return Finding(
		tool="nmap",
		category="network",
		severity=severity,
		title=title,
		description=description,
		target=host,
		evidence=evidence,
		raw_output={
			"host": host,
			"port": port,
			"proto": proto,
			"state": svc.get("state"),
			"name": service_name,
			"product": product,
			"version": version,
		},
	)
