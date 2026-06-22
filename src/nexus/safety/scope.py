"""Scope allowlist default-deny con resolución DNS (anti DNS-rebinding/SSRF). D-003."""
from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Decision:
    """Resultado de evaluar un target contra el scope."""

    allowed: bool
    target_raw: str
    target_resolved: str | None  # "ip:port" tras DNS; None si DNS falló
    reason: str


def parse_target(target: str) -> tuple[str, int | None]:
    """Extrae (host, port) de un host, host:port o URL http(s)://host[:port]/..."""
    raw = target.strip()
    if "://" in raw:
        parts = urlsplit(raw)
        return parts.hostname or "", parts.port
    if ":" in raw and raw.count(":") == 1:
        host, _, port = raw.partition(":")
        return host, int(port) if port.isdigit() else None
    return raw, None


def _entry_matches(resolved_ip: str, port: int | None, entry: str) -> bool:
    entry = entry.strip()
    if not entry:
        return False
    # CIDR
    if "/" in entry:
        try:
            return ipaddress.ip_address(resolved_ip) in ipaddress.ip_network(entry, strict=False)
        except ValueError:
            return False
    # host:port (strict port) — only meaningful when entry host is an IP literal
    if ":" in entry and entry.count(":") == 1:
        ehost, _, eport = entry.partition(":")
        return ehost == resolved_ip and eport.isdigit() and port == int(eport)
    # host only -> matches any port on that IP
    return entry == resolved_ip


def resolve_and_check(target: str, allowlist: tuple[str, ...]) -> Decision:
    """Resuelve el target y valida el IP:port resuelto contra la allowlist. Default-deny."""
    if not allowlist:
        return Decision(False, target, None, "empty allowlist -> deny-all")
    host, port = parse_target(target)
    try:
        infos = socket.getaddrinfo(host, port or None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as ex:
        return Decision(False, target, None, f"dns failure: {ex}")
    if not infos:
        return Decision(False, target, None, "dns failure: no records")
    resolved_ip = str(infos[0][4][0])
    resolved = f"{resolved_ip}:{port}" if port is not None else resolved_ip
    for entry in allowlist:
        if _entry_matches(resolved_ip, port, entry):
            return Decision(True, target, resolved, f"resolved {resolved} in allowlist")
    return Decision(False, target, resolved, f"{resolved} not in allowlist")
