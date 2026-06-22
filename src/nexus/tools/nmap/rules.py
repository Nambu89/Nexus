"""Reglas deterministas de severidad para puertos abiertos en un scan nmap.

La lógica aquí NUNCA depende del LLM: son reglas en código que cualquiera
puede leer, auditar y modificar. Así los findings son reproducibles.

Criterio general:
- `high`: servicios con auth plaintext, DBs expuestas a la red, SMB/NetBIOS/RDP,
  servicios de administración remota vulnerables.
- `medium`: servicios legítimos pero con riesgo típico (info disclosure, auth
  débil por defecto, RPC Windows, FTP).
- `info`: puertos estándar esperados (SSH, HTTP, HTTPS).
- `low`: puertos privilegiados (<1024) no reconocidos en la tabla.
- Default `info`: puertos efímeros (>=1024) no mapeados.

Nota: nmap devuelve `service_name` del parseo de banners (-sV). Aquí lo usamos
sólo para enriquecer la razón humana; la severidad SIEMPRE viene del número
de puerto, para que dos runs con el mismo target den el mismo resultado.
"""

from __future__ import annotations

from nexus.models.finding import Severity

# (port) -> (severity, razón legible en español)
_PORT_RULES: dict[int, tuple[Severity, str]] = {
	# --- Plaintext auth (histórico, en desuso) ---
	23: ("high", "Telnet expuesto: protocolo sin cifrado, auth plaintext"),
	512: ("high", "rexec expuesto: auth plaintext"),
	513: ("high", "rlogin expuesto: auth plaintext"),
	514: ("high", "rsh expuesto: auth plaintext"),
	# --- Windows SMB / NetBIOS ---
	139: ("high", "NetBIOS Session (SMB legacy) expuesto"),
	445: ("high", "SMB expuesto: superficie típica de EternalBlue / null session"),
	# --- Remote admin ---
	3389: ("high", "RDP expuesto: target frecuente de bruteforce / BlueKeep"),
	5900: ("high", "VNC expuesto: auth débil por defecto"),
	# --- NFS / RPC ---
	2049: ("high", "NFS expuesto: posible lectura sin auth"),
	135: ("medium", "Windows RPC expuesto: superficie de ataque amplia"),
	# --- Databases expuestas a red ---
	1433: ("high", "MSSQL expuesta a red"),
	1434: ("medium", "MSSQL Browser expuesto"),
	3306: ("high", "MySQL expuesta a red"),
	5432: ("high", "PostgreSQL expuesta a red"),
	6379: ("high", "Redis expuesta: sin auth por defecto"),
	11211: ("high", "Memcached expuesto: amplificación UDP / info leaks"),
	27017: ("high", "MongoDB expuesta a red"),
	# --- FTP / correo / directorios ---
	21: ("medium", "FTP expuesto: sin TLS por defecto"),
	25: ("medium", "SMTP: validar open relay y auth"),
	110: ("medium", "POP3 plaintext: validar STARTTLS"),
	143: ("medium", "IMAP plaintext: validar STARTTLS"),
	161: ("medium", "SNMP: validar community strings por defecto"),
	53: ("medium", "DNS: validar recursión abierta"),
	# --- Esperados / benignos (el riesgo real se evalúa con otras tools) ---
	22: ("info", "SSH abierto"),
	80: ("info", "HTTP abierto"),
	443: ("info", "HTTPS abierto"),
}


def classify_port(port: int, service_name: str = "") -> tuple[Severity, str]:
	"""Clasifica un puerto TCP/UDP según reglas deterministas.

	Args:
		port: número de puerto.
		service_name: nombre del servicio detectado por nmap -sV (opcional, sólo
			se usa para enriquecer la razón cuando el puerto no está mapeado).

	Returns:
		Tupla `(severity, razón humana)`. La razón explica el porqué de la
		severidad en castellano y va a parar al campo `description` del Finding.
	"""
	if port in _PORT_RULES:
		return _PORT_RULES[port]
	if port < 1024:
		svc = service_name or "servicio no reconocido"
		return (
			"low",
			f"Puerto privilegiado fuera de la lista de bien conocidos ({svc})",
		)
	svc = service_name or "servicio no reconocido"
	return ("info", f"Puerto efímero abierto ({svc})")
