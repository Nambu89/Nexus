#!/usr/bin/env python3
"""PreToolUse gate para el tool Bash. Default-deny: un comando se permite solo si
el token líder de cada sub-comando está en SAFE_COMMANDS y ninguna DENY_RULE casa.
Protocolo: lee el payload JSON del hook por stdin; exit 0 = allow, exit 2 = block
(la razón en stderr se devuelve a Claude). Solo stdlib."""
import json
import re
import sys

DENY_RULES = [
    r"\brm\s+-[a-z]*r[a-z]*f|\brm\s+-[a-z]*f[a-z]*r",       # rm -rf / -fr
    r"\brm\s+-[rf]+\s+(/|~|\$HOME|\*)",                      # rm -rf root/home/glob
    r"\bgit\s+clean\s+-[a-z]*f[a-z]*d|\bgit\s+clean\s+-[a-z]*d[a-z]*f",
    r"\bgit\s+reset\s+--hard",
    r"\bgit\s+push\b[^\n]*--force(?!-with-lease)",
    r"\bgit\s+push\s+-f\b",
    r"\bgit\s+filter-branch\b",
    r"\bchmod\s+-?R?\s*777",
    r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(sh|bash|zsh|python)",
    r">\s*\.env(\.|\b)",
    r"\bmkfs\b|\bdd\s+if=[^\n]*of=/dev/|:\(\)\s*\{",
    r"\bshutdown\b|\breboot\b|\bhalt\b",
    r"\bsudo\b",
]

SAFE_COMMANDS = {
    "ls", "cat", "head", "tail", "wc", "find", "grep", "rg", "echo", "pwd",
    "cd", "mkdir", "touch", "cp", "mv", "tree", "which", "where", "type",
    "git", "python", "python3", "py", "pip", "pip3", "pytest", "ruff",
    "mypy", "docker", "docker-compose", "nmap", "nexus", "node", "npx",
    "test", "true", "false", "env", "export", "sort", "uniq", "diff",
}

SAFE_GIT_SUBCOMMANDS = {
    "status", "log", "diff", "show", "branch", "add", "commit", "pull",
    "fetch", "push", "init", "remote", "config", "rev-parse", "ls-files",
    "stash", "checkout", "switch", "restore", "tag", "describe", "clone",
}

_SPLITTERS = re.compile(r"&&|\|\||\||;|\n")


def _leading_token(segment: str) -> str:
    segment = segment.strip()
    while re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", segment):
        segment = segment.split(None, 1)[1] if " " in segment else ""
    parts = segment.split()
    return parts[0] if parts else ""


def _git_subcommand(segment: str) -> str:
    parts = [p for p in segment.strip().split() if not p.startswith("-")]
    return parts[1] if len(parts) > 1 else ""


def decide(command: str) -> tuple[bool, str]:
    """Devuelve (allowed, reason)."""
    if not command or not command.strip():
        return True, ""
    for rule in DENY_RULES:
        if re.search(rule, command, re.IGNORECASE):
            return False, f"bash_gate: comando denegado por regla de seguridad."
    for segment in _SPLITTERS.split(command):
        tok = _leading_token(segment)
        if not tok:
            continue
        base = tok.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        if base not in SAFE_COMMANDS:
            return False, (
                f"bash_gate: '{base}' no está en la allow-list (default-deny). "
                f"Añádelo a SAFE_COMMANDS si es seguro."
            )
        if base == "git":
            sub = _git_subcommand(segment)
            if sub and sub not in SAFE_GIT_SUBCOMMANDS:
                return False, f"bash_gate: 'git {sub}' no permitido."
    return True, ""


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0  # fail-open ante payload malformado (no romper la sesión)
    command = (payload.get("tool_input") or {}).get("command", "")
    allowed, reason = decide(command)
    if not allowed:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
