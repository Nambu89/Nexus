# Safety Policy-Gateway Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `src/nexus/safety/` — a code-enforced PRE-action gateway (`@guard(risk=...)` decorator) that every pentest tool passes through before any network call, enforcing scope allowlist (default-deny, DNS-resolved), HITL-for-exploit, kill-switch and append-only JSONL audit.

**Architecture:** A decorator `@guard(risk)` wraps each `@tool` function (below the `@tool` decorator). On call it runs `enforce()` — a 4-stage pipeline (kill-switch → scope → policy/HITL → audit) — before delegating to the original function. Any deny raises `GuardError`; the wrapper catches it and returns a "blocked by policy" JSON string in the same shape the tools already return, and the decision is audited. stdlib only.

**Tech Stack:** Python 3.12 stdlib (`socket`, `ipaddress`, `json`, `sys`, `os`, `pathlib`, `dataclasses`, `enum`, `functools`, `datetime`), pytest, ruff, mypy. Microsoft Agent Framework `@tool`.

## Global Constraints

- **Design doc:** `docs/design/2026-06-22-safety-policy-gateway.md` (decisions D-001..D-008). Honor it verbatim.
- **stdlib only** for `src/nexus/safety/` — NO new dependencies (ponytail/YAGNI). DNS=`socket.getaddrinfo`, CIDR=`ipaddress`, JSONL=`json`, tty=`sys.stdin.isatty()`.
- **Fail-closed everywhere:** empty allowlist → deny-all; DNS failure → deny; `not isatty()` → deny; kill-switch active → deny. Default-deny on any non-match.
- **HITL only for `Risk.EXPLOIT`.** `Risk.RECON` and `Risk.ACTIVE` run autonomously (but audited).
- **Do NOT** change any tool's public signature or its `core.py`; do NOT touch `findings.db` / `storage/schema.py`; do NOT build offensive tools (no `Risk.EXPLOIT` tool exists yet — the level is defined+tested only).
- **`@tool` functions return `str`** (a JSON document). On block, the decorator returns `json.dumps({"target": <target>, "count": 0, "findings": [], "blocked": <reason>}, ensure_ascii=False)`.
- **Decorator order in tool.py:** `@tool(...)` ON TOP, `@guard(risk=...)` directly above the function (so `@guard` wraps the raw fn, `@tool` wraps the guarded one). Use `functools.wraps` so `inspect.signature` (which agent_framework uses for schema) still sees the original signature via `__wrapped__`.
- **Allowlist semantics (PM-resolved):** an allowlist entry `host` (no port) matches ANY port on that host; an entry `host:port` matches only that port. CIDR entries match by IP membership (any port).
- **Verify command:** `pytest -q && ruff check . && mypy src` (must finish <60s).
- **Commits:** the project's `bash_gate` hook gates the Bash tool — make `git add`/`commit` via the **PowerShell tool**. End every commit message with a blank line then `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- **Tests live in** `tests/safety/`. `tests/` is already a package; create `tests/safety/__init__.py`. Tests import `from nexus.safety...` normally (project installed `-e`).

### Canonical interfaces (used across tasks)
- `nexus.safety.policy.Risk(IntEnum)`: `RECON=1, ACTIVE=2, EXPLOIT=3`.
- `nexus.safety.policy.decide_hitl_required(risk: Risk) -> bool`.
- `nexus.safety.killswitch.is_killed(sentinel: Path | None = None) -> bool`.
- `nexus.safety.scope.Decision` (frozen dataclass): `allowed: bool`, `target_raw: str`, `target_resolved: str | None`, `reason: str`.
- `nexus.safety.scope.parse_target(target: str) -> tuple[str, int | None]` (host, port).
- `nexus.safety.scope.resolve_and_check(target: str, allowlist: tuple[str, ...]) -> Decision`.
- `nexus.safety.audit.record(path: Path, *, tool: str, target_raw: str, target_resolved: str | None, risk: Risk, decision: str, reason: str) -> None`.
- `nexus.safety.hitl.confirm(*, tool: str, target: str, risk: Risk) -> bool`.
- `nexus.safety.guard.GuardError(Exception)`.
- `nexus.safety.guard.enforce(*, tool_name: str, target: str, risk: Risk, allowlist: tuple[str, ...], audit_path: Path, kill_sentinel: Path) -> Decision`.
- `nexus.safety.guard.guard(risk: Risk)` — the decorator.
- Public API (`nexus.safety.__init__`): `guard`, `Risk`, `GuardError`.

---

## Task 1: `policy.py` — Risk levels

**Files:**
- Create: `src/nexus/safety/__init__.py` (empty for now), `src/nexus/safety/policy.py`
- Create: `tests/safety/__init__.py` (empty), `tests/safety/test_policy.py`

**Interfaces:**
- Produces: `Risk(IntEnum)` (RECON=1, ACTIVE=2, EXPLOIT=3); `decide_hitl_required(risk: Risk) -> bool`.

- [ ] **Step 1: Write the failing test** — `tests/safety/test_policy.py`

```python
from nexus.safety.policy import Risk, decide_hitl_required


def test_risk_ordering():
    assert Risk.RECON < Risk.ACTIVE < Risk.EXPLOIT


def test_hitl_only_for_exploit():
    assert decide_hitl_required(Risk.EXPLOIT) is True
    assert decide_hitl_required(Risk.RECON) is False
    assert decide_hitl_required(Risk.ACTIVE) is False
```

- [ ] **Step 2: Run test, verify it fails**

Run: `pytest tests/safety/test_policy.py -q`
Expected: FAIL (ModuleNotFoundError: nexus.safety).

- [ ] **Step 3: Create `src/nexus/safety/__init__.py`** (empty placeholder; real API added in Task 7) and `src/nexus/safety/policy.py`

`src/nexus/safety/__init__.py`: empty file.

`src/nexus/safety/policy.py`:
```python
"""Niveles de riesgo de una acción de pentest y la regla de HITL."""
from __future__ import annotations

from enum import IntEnum


class Risk(IntEnum):
    """Severidad creciente de una acción. HITL solo para EXPLOIT (D-004)."""

    RECON = 1    # solo lectura: nmap, http GET, dir enum
    ACTIVE = 2   # probes de detección no-destructivos: sqli/xss/ssti detection
    EXPLOIT = 3  # state-changing / write / explotación real -> HITL obligatorio


def decide_hitl_required(risk: Risk) -> bool:
    """True si la acción exige aprobación humana (solo EXPLOIT)."""
    return risk is Risk.EXPLOIT
```

- [ ] **Step 4: Run test, verify it passes**

Run: `pytest tests/safety/test_policy.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit** (via PowerShell tool)

```
git add src/nexus/safety/__init__.py src/nexus/safety/policy.py tests/safety/__init__.py tests/safety/test_policy.py
git commit -m "feat(safety): Risk levels + HITL rule"
```

---

## Task 2: `killswitch.py` — emergency stop

**Files:**
- Create: `src/nexus/safety/killswitch.py`, `tests/safety/test_killswitch.py`

**Interfaces:**
- Produces: `is_killed(sentinel: Path | None = None) -> bool`.

- [ ] **Step 1: Write the failing test** — `tests/safety/test_killswitch.py`

```python
from pathlib import Path

from nexus.safety.killswitch import is_killed


def test_not_killed_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("NEXUS_KILL", raising=False)
    assert is_killed(tmp_path / "absent") is False


def test_killed_by_env(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_KILL", "1")
    assert is_killed(tmp_path / "absent") is True


def test_killed_by_sentinel_file(tmp_path, monkeypatch):
    monkeypatch.delenv("NEXUS_KILL", raising=False)
    sentinel = tmp_path / ".nexus-kill"
    sentinel.write_text("", encoding="utf-8")
    assert is_killed(sentinel) is True


def test_env_other_value_not_killed(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_KILL", "0")
    assert is_killed(tmp_path / "absent") is False
```

- [ ] **Step 2: Run test, verify it fails**

Run: `pytest tests/safety/test_killswitch.py -q`
Expected: FAIL (cannot import name is_killed).

- [ ] **Step 3: Implement `src/nexus/safety/killswitch.py`**

```python
"""Kill-switch global: env NEXUS_KILL=1 o existencia de un fichero sentinel."""
from __future__ import annotations

import os
from pathlib import Path


def is_killed(sentinel: Path | None = None) -> bool:
    """True si el kill-switch está activo (deny-all). D-007."""
    if os.getenv("NEXUS_KILL") == "1":
        return True
    return sentinel is not None and sentinel.exists()
```

- [ ] **Step 4: Run test, verify it passes**

Run: `pytest tests/safety/test_killswitch.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit** (PowerShell)

```
git add src/nexus/safety/killswitch.py tests/safety/test_killswitch.py
git commit -m "feat(safety): kill-switch sentinel (env + file)"
```

---

## Task 3: `scope.py` — allowlist + DNS-resolved scope check

**Files:**
- Create: `src/nexus/safety/scope.py`, `tests/safety/test_scope.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `Decision` (frozen dataclass: `allowed: bool`, `target_raw: str`, `target_resolved: str | None`, `reason: str`); `parse_target(target: str) -> tuple[str, int | None]`; `resolve_and_check(target: str, allowlist: tuple[str, ...]) -> Decision`.

- [ ] **Step 1: Write the failing test** — `tests/safety/test_scope.py`

```python
import socket

import pytest

from nexus.safety.scope import Decision, parse_target, resolve_and_check

LAB = ("127.0.0.1", "127.0.0.1:3000", "10.0.0.0/24")


def _fake_getaddrinfo(ip):
    # Mimics socket.getaddrinfo returning one IPv4 record resolving to `ip`.
    return lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]


def test_parse_host_only():
    assert parse_target("127.0.0.1") == ("127.0.0.1", None)


def test_parse_host_port():
    assert parse_target("127.0.0.1:3000") == ("127.0.0.1", 3000)


def test_parse_url():
    assert parse_target("http://127.0.0.1:8081/admin") == ("127.0.0.1", 8081)


def test_parse_url_no_port():
    assert parse_target("http://localhost/x") == ("localhost", None)


def test_empty_allowlist_denies(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("127.0.0.1"))
    d = resolve_and_check("127.0.0.1:3000", ())
    assert d.allowed is False
    assert "empty allowlist" in d.reason


def test_host_only_entry_matches_any_port(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("127.0.0.1"))
    d = resolve_and_check("http://127.0.0.1:9999/x", ("127.0.0.1",))
    assert d.allowed is True
    assert d.target_resolved == "127.0.0.1:9999"


def test_host_port_entry_is_strict(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("127.0.0.1"))
    allowed = resolve_and_check("127.0.0.1:3000", ("127.0.0.1:3000",))
    assert allowed.allowed is True
    blocked = resolve_and_check("127.0.0.1:5432", ("127.0.0.1:3000",))
    assert blocked.allowed is False


def test_cidr_membership(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("10.0.0.5"))
    d = resolve_and_check("internal.test:80", ("10.0.0.0/24",))
    assert d.allowed is True


def test_resolves_outside_allowlist_denies(monkeypatch):
    # hostname resolves to a non-lab IP -> deny (anti DNS-rebinding).
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("8.8.8.8"))
    d = resolve_and_check("evil.test:3000", LAB)
    assert d.allowed is False
    assert d.target_resolved == "8.8.8.8:3000"


def test_dns_failure_denies(monkeypatch):
    def boom(*a, **k):
        raise socket.gaierror("name resolution failed")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    d = resolve_and_check("nonexistent.test", LAB)
    assert d.allowed is False
    assert d.target_resolved is None
    assert "dns" in d.reason.lower()
```

- [ ] **Step 2: Run test, verify it fails**

Run: `pytest tests/safety/test_scope.py -q`
Expected: FAIL (cannot import name Decision).

- [ ] **Step 3: Implement `src/nexus/safety/scope.py`**

```python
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
    resolved_ip = infos[0][4][0]
    resolved = f"{resolved_ip}:{port}" if port is not None else resolved_ip
    for entry in allowlist:
        if _entry_matches(resolved_ip, port, entry):
            return Decision(True, target, resolved, f"resolved {resolved} in allowlist")
    return Decision(False, target, resolved, f"{resolved} not in allowlist")
```

- [ ] **Step 4: Run test, verify it passes**

Run: `pytest tests/safety/test_scope.py -q`
Expected: PASS (10 passed).

- [ ] **Step 5: Commit** (PowerShell)

```
git add src/nexus/safety/scope.py tests/safety/test_scope.py
git commit -m "feat(safety): scope allowlist + DNS-resolved check (default-deny)"
```

---

## Task 4: `audit.py` — append-only JSONL audit trail

**Files:**
- Create: `src/nexus/safety/audit.py`, `tests/safety/test_audit.py`

**Interfaces:**
- Consumes: `Risk` (Task 1).
- Produces: `record(path: Path, *, tool: str, target_raw: str, target_resolved: str | None, risk: Risk, decision: str, reason: str) -> None`.

- [ ] **Step 1: Write the failing test** — `tests/safety/test_audit.py`

```python
import json

from nexus.safety.audit import record
from nexus.safety.policy import Risk


def test_record_appends_one_jsonl_line(tmp_path):
    p = tmp_path / "audit.log"
    record(p, tool="nmap_quick_scan", target_raw="127.0.0.1:3000",
           target_resolved="127.0.0.1:3000", risk=Risk.RECON,
           decision="allow", reason="in allowlist")
    record(p, tool="http_probe", target_raw="evil:80", target_resolved="8.8.8.8:80",
           risk=Risk.RECON, decision="deny", reason="not in allowlist")
    lines = p.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["tool"] == "nmap_quick_scan"
    assert first["risk"] == "RECON"
    assert first["decision"] == "allow"
    assert first["target_resolved"] == "127.0.0.1:3000"
    assert "timestamp" in first
    assert json.loads(lines[1])["decision"] == "deny"


def test_record_handles_null_resolved(tmp_path):
    p = tmp_path / "audit.log"
    record(p, tool="http_probe", target_raw="nx", target_resolved=None,
           risk=Risk.ACTIVE, decision="deny", reason="dns failure")
    entry = json.loads(p.read_text(encoding="utf-8").splitlines()[0])
    assert entry["target_resolved"] is None
    assert entry["risk"] == "ACTIVE"
```

- [ ] **Step 2: Run test, verify it fails**

Run: `pytest tests/safety/test_audit.py -q`
Expected: FAIL (cannot import name record).

- [ ] **Step 3: Implement `src/nexus/safety/audit.py`**

```python
"""Audit trail append-only en JSONL (D-006). Una línea JSON por decisión."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from nexus.safety.policy import Risk


def record(
    path: Path,
    *,
    tool: str,
    target_raw: str,
    target_resolved: str | None,
    risk: Risk,
    decision: str,
    reason: str,
) -> None:
    """Añade una línea JSON al audit log. Crea el fichero si no existe."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tool": tool,
        "target_raw": target_raw,
        "target_resolved": target_resolved,
        "risk": risk.name,
        "decision": decision,
        "reason": reason,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
```

- [ ] **Step 4: Run test, verify it passes**

Run: `pytest tests/safety/test_audit.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit** (PowerShell)

```
git add src/nexus/safety/audit.py tests/safety/test_audit.py
git commit -m "feat(safety): append-only JSONL audit trail"
```

---

## Task 5: `hitl.py` — interactive approval prompt

**Files:**
- Create: `src/nexus/safety/hitl.py`, `tests/safety/test_hitl.py`

**Interfaces:**
- Consumes: `Risk` (Task 1).
- Produces: `confirm(*, tool: str, target: str, risk: Risk) -> bool`.

- [ ] **Step 1: Write the failing test** — `tests/safety/test_hitl.py`

```python
import sys

from nexus.safety.hitl import confirm
from nexus.safety.policy import Risk


def test_non_tty_denies(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert confirm(tool="exploit_x", target="127.0.0.1:3000", risk=Risk.EXPLOIT) is False


def test_tty_yes_approves(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "y")
    assert confirm(tool="exploit_x", target="127.0.0.1:3000", risk=Risk.EXPLOIT) is True


def test_tty_empty_denies(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "")
    assert confirm(tool="exploit_x", target="127.0.0.1:3000", risk=Risk.EXPLOIT) is False


def test_tty_no_denies(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "n")
    assert confirm(tool="exploit_x", target="127.0.0.1:3000", risk=Risk.EXPLOIT) is False
```

- [ ] **Step 2: Run test, verify it fails**

Run: `pytest tests/safety/test_hitl.py -q`
Expected: FAIL (cannot import name confirm).

- [ ] **Step 3: Implement `src/nexus/safety/hitl.py`**

```python
"""HITL: prompt CLI interactivo per-action. No-tty -> deny (D-005)."""
from __future__ import annotations

import sys

from nexus.safety.policy import Risk


def confirm(*, tool: str, target: str, risk: Risk) -> bool:
    """Pide aprobación humana en terminal. Default deny; no-tty -> deny."""
    if not sys.stdin.isatty():
        return False
    prompt = (
        f"\n[HITL] Acción intrusiva ({risk.name}) de '{tool}' contra '{target}'.\n"
        f"¿Autorizar? [y/N]: "
    )
    answer = input(prompt).strip().lower()
    return answer in {"y", "yes"}
```

- [ ] **Step 4: Run test, verify it passes**

Run: `pytest tests/safety/test_hitl.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit** (PowerShell)

```
git add src/nexus/safety/hitl.py tests/safety/test_hitl.py
git commit -m "feat(safety): HITL CLI prompt (non-tty denies)"
```

---

## Task 6: `guard.py` — pipeline + decorator

**Files:**
- Create: `src/nexus/safety/guard.py`, `tests/safety/test_guard.py`

**Interfaces:**
- Consumes: `Risk`, `decide_hitl_required` (Task 1), `is_killed` (Task 2), `resolve_and_check`, `Decision` (Task 3), `record` (Task 4), `confirm` (Task 5).
- Produces: `GuardError(Exception)`; `enforce(*, tool_name, target, risk, allowlist, audit_path, kill_sentinel) -> Decision`; `guard(risk: Risk)` decorator.

- [ ] **Step 1: Write the failing test** — `tests/safety/test_guard.py`

```python
import json

import pytest

import nexus.safety.guard as g
from nexus.safety.guard import GuardError, enforce, guard
from nexus.safety.policy import Risk
from nexus.safety.scope import Decision

LAB = ("127.0.0.1", "127.0.0.1:3000")


@pytest.fixture
def patched(monkeypatch, tmp_path):
    """Patch the pipeline collaborators inside guard's namespace."""
    calls = {"audit": []}
    monkeypatch.setattr(g, "is_killed", lambda sentinel=None: False)
    monkeypatch.setattr(g, "resolve_and_check",
                        lambda t, a: Decision(True, t, "127.0.0.1:3000", "ok"))
    monkeypatch.setattr(g, "confirm", lambda **k: True)
    monkeypatch.setattr(g, "record",
                        lambda path, **kw: calls["audit"].append(kw))
    return calls, tmp_path


def _enforce(tmp, risk=Risk.RECON):
    return enforce(tool_name="t", target="127.0.0.1:3000", risk=risk,
                   allowlist=LAB, audit_path=tmp / "a.log",
                   kill_sentinel=tmp / ".nexus-kill")


def test_enforce_allows_recon_no_hitl(patched):
    calls, tmp = patched
    d = _enforce(tmp, Risk.RECON)
    assert d.allowed is True
    assert calls["audit"][-1]["decision"] == "allow"


def test_enforce_killswitch_denies(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "is_killed", lambda sentinel=None: True)
    with pytest.raises(GuardError):
        _enforce(tmp)
    assert calls["audit"][-1]["decision"] == "deny"
    assert "kill" in calls["audit"][-1]["reason"].lower()


def test_enforce_scope_deny_raises(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "resolve_and_check",
                        lambda t, a: Decision(False, t, "8.8.8.8:3000", "not in allowlist"))
    with pytest.raises(GuardError):
        _enforce(tmp)
    assert calls["audit"][-1]["decision"] == "deny"


def test_enforce_exploit_hitl_yes_approved(patched):
    calls, tmp = patched
    d = _enforce(tmp, Risk.EXPLOIT)
    assert d.allowed is True
    assert calls["audit"][-1]["decision"] == "approved"


def test_enforce_exploit_hitl_no_denies(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "confirm", lambda **k: False)
    with pytest.raises(GuardError):
        _enforce(tmp, Risk.EXPLOIT)
    assert calls["audit"][-1]["decision"] == "deny"


def test_decorator_blocks_returns_json(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "resolve_and_check",
                        lambda t, a: Decision(False, t, None, "dns failure"))
    monkeypatch.setattr(g, "_runtime_params",
                        lambda: (LAB, tmp / "a.log", tmp / ".nexus-kill"))

    @guard(risk=Risk.RECON)
    def fake_tool(url: str) -> str:
        return json.dumps({"ran": True})

    out = fake_tool("http://evil.test/x")
    payload = json.loads(out)
    assert payload["blocked"].startswith("blocked by policy")
    assert payload["count"] == 0
    assert payload["findings"] == []


def test_decorator_allows_calls_fn(patched, monkeypatch):
    calls, tmp = patched
    monkeypatch.setattr(g, "_runtime_params",
                        lambda: (LAB, tmp / "a.log", tmp / ".nexus-kill"))

    @guard(risk=Risk.RECON)
    def fake_tool(url: str) -> str:
        return json.dumps({"ran": True})

    assert json.loads(fake_tool("127.0.0.1:3000"))["ran"] is True


def test_decorator_preserves_signature(patched, monkeypatch):
    import inspect

    monkeypatch.setattr(g, "_runtime_params",
                        lambda: (LAB, tmp_path_unused := (None,), None))  # not used here

    @guard(risk=Risk.RECON)
    def fake_tool(url: str) -> str:
        return "x"

    sig = inspect.signature(fake_tool)
    assert list(sig.parameters) == ["url"]
```

- [ ] **Step 2: Run test, verify it fails**

Run: `pytest tests/safety/test_guard.py -q`
Expected: FAIL (cannot import name enforce).

- [ ] **Step 3: Implement `src/nexus/safety/guard.py`**

```python
"""Pipeline de seguridad (enforce) + decorador @guard. D-001, D-002.

Orden: kill-switch -> scope -> policy/HITL -> audit. Cualquier deny -> GuardError
(tras auditar). El decorador captura GuardError y devuelve un JSON "blocked".
"""
from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any, Callable, TypeVar

from nexus.safety.audit import record
from nexus.safety.hitl import confirm
from nexus.safety.killswitch import is_killed
from nexus.safety.policy import Risk, decide_hitl_required
from nexus.safety.scope import Decision, resolve_and_check

F = TypeVar("F", bound=Callable[..., str])


class GuardError(Exception):
    """La acción fue denegada por la pipeline de seguridad. core.py no corre."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _audit(audit_path: Path, *, tool: str, dec: Decision, risk: Risk, decision: str) -> None:
    record(audit_path, tool=tool, target_raw=dec.target_raw,
           target_resolved=dec.target_resolved, risk=risk,
           decision=decision, reason=dec.reason)


def enforce(
    *,
    tool_name: str,
    target: str,
    risk: Risk,
    allowlist: tuple[str, ...],
    audit_path: Path,
    kill_sentinel: Path,
) -> Decision:
    """Corre la pipeline. Audita SIEMPRE. Lanza GuardError en cualquier deny."""
    # 1. kill-switch
    if is_killed(kill_sentinel):
        dec = Decision(False, target, None, "kill-switch active")
        _audit(audit_path, tool=tool_name, dec=dec, risk=risk, decision="deny")
        raise GuardError(dec.reason)
    # 2. scope
    dec = resolve_and_check(target, allowlist)
    if not dec.allowed:
        _audit(audit_path, tool=tool_name, dec=dec, risk=risk, decision="deny")
        raise GuardError(dec.reason)
    # 3. policy / HITL
    if decide_hitl_required(risk):
        if not confirm(tool=tool_name, target=target, risk=risk):
            denied = Decision(False, dec.target_raw, dec.target_resolved, "HITL denied")
            _audit(audit_path, tool=tool_name, dec=denied, risk=risk, decision="deny")
            raise GuardError(denied.reason)
        _audit(audit_path, tool=tool_name, dec=dec, risk=risk, decision="approved")
        return dec
    # 4. audit allow
    _audit(audit_path, tool=tool_name, dec=dec, risk=risk, decision="allow")
    return dec


def _runtime_params() -> tuple[tuple[str, ...], Path, Path]:
    """Lee allowlist/audit_path/kill_sentinel del CONFIG en tiempo de llamada.

    Aislado en una función para que los tests lo puedan parchear sin tocar CONFIG.
    """
    from nexus.config import CONFIG

    return CONFIG.scope_allowlist, CONFIG.audit_path, CONFIG.kill_sentinel


def _extract_target(args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    if "target" in kwargs:
        return str(kwargs["target"])
    if "url" in kwargs:
        return str(kwargs["url"])
    if args:
        return str(args[0])
    raise TypeError("guard: la tool no expone 'target' ni 'url' como primer argumento")


def guard(risk: Risk) -> Callable[[F], F]:
    """Decorador: envuelve una @tool. Corre enforce() antes de la fn original.

    En deny devuelve un JSON 'blocked' con la misma forma que retornan las tools.
    """

    def decorator(fn: F) -> F:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> str:
            target = _extract_target(args, kwargs)
            allowlist, audit_path, kill_sentinel = _runtime_params()
            try:
                enforce(tool_name=fn.__name__, target=target, risk=risk,
                        allowlist=allowlist, audit_path=audit_path,
                        kill_sentinel=kill_sentinel)
            except GuardError as ex:
                return json.dumps(
                    {"target": target, "count": 0, "findings": [],
                     "blocked": f"blocked by policy: {ex.reason}"},
                    ensure_ascii=False,
                )
            return fn(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator
```

> Note for the test `test_decorator_preserves_signature`: simplify it to not patch `_runtime_params` with a broken tuple — the signature check never calls the wrapper. Use:
> ```python
> def test_decorator_preserves_signature():
>     import inspect
>     @guard(risk=Risk.RECON)
>     def fake_tool(url: str) -> str:
>         return "x"
>     assert list(inspect.signature(fake_tool).parameters) == ["url"]
> ```
> Replace the Step-1 version of that test with this one before running.

- [ ] **Step 4: Run test, verify it passes**

Run: `pytest tests/safety/test_guard.py -q`
Expected: PASS (8 passed).

- [ ] **Step 5: Commit** (PowerShell)

```
git add src/nexus/safety/guard.py tests/safety/test_guard.py
git commit -m "feat(safety): enforce pipeline + @guard decorator"
```

---

## Task 7: public API + config wiring

**Files:**
- Modify: `src/nexus/safety/__init__.py`
- Modify: `src/nexus/config.py` (add 3 fields)
- Create: `tests/safety/test_api_and_config.py`

**Interfaces:**
- Consumes: `guard`, `GuardError` (Task 6), `Risk` (Task 1).
- Produces: `nexus.safety.{guard, Risk, GuardError}`; `CONFIG.scope_allowlist: tuple[str, ...]`, `CONFIG.audit_path: Path`, `CONFIG.kill_sentinel: Path`.

- [ ] **Step 1: Write the failing test** — `tests/safety/test_api_and_config.py`

```python
from pathlib import Path


def test_public_api():
    from nexus.safety import GuardError, Risk, guard
    assert Risk.EXPLOIT.name == "EXPLOIT"
    assert callable(guard)
    assert issubclass(GuardError, Exception)


def test_config_defaults(monkeypatch):
    for var in ("NEXUS_SCOPE_ALLOWLIST", "NEXUS_AUDIT_PATH", "NEXUS_KILL_SENTINEL"):
        monkeypatch.delenv(var, raising=False)
    import importlib

    import nexus.config as cfg
    importlib.reload(cfg)
    c = cfg.Config()
    assert "127.0.0.1" in c.scope_allowlist
    assert "127.0.0.1:3000" in c.scope_allowlist
    assert isinstance(c.audit_path, Path)
    assert isinstance(c.kill_sentinel, Path)
    assert c.kill_sentinel.name == ".nexus-kill"


def test_config_allowlist_from_env(monkeypatch):
    monkeypatch.setenv("NEXUS_SCOPE_ALLOWLIST", "10.0.0.1,10.0.0.2:80")
    import importlib

    import nexus.config as cfg
    importlib.reload(cfg)
    c = cfg.Config()
    assert c.scope_allowlist == ("10.0.0.1", "10.0.0.2:80")
```

- [ ] **Step 2: Run test, verify it fails**

Run: `pytest tests/safety/test_api_and_config.py -q`
Expected: FAIL (ImportError: cannot import guard from nexus.safety, or Config has no scope_allowlist).

- [ ] **Step 3: Implement the API and config**

`src/nexus/safety/__init__.py` (replace empty file):
```python
"""Safety policy-gateway: enforcement de líneas rojas en código (D-001..D-008)."""
from nexus.safety.guard import GuardError, guard
from nexus.safety.policy import Risk

__all__ = ["GuardError", "Risk", "guard"]
```

`src/nexus/config.py` — add these three fields inside the `Config` dataclass (alongside the existing Ollama/lab/db fields; match the file's existing field style and `from pathlib import Path` import — add the import if missing). Place after the existing `db_path` field:
```python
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
```

> If `src/nexus/config.py` does not already `from pathlib import Path`, add it at the top with the other imports. If the existing `Config` is a `@dataclass(frozen=True)`, these three fields with defaults are valid (tuple/Path are fine as defaults). Do NOT reorder or change existing fields.

- [ ] **Step 4: Run test, verify it passes**

Run: `pytest tests/safety/test_api_and_config.py -q`
Expected: PASS (3 passed).

- [ ] **Step 5: Run the full safety suite + lint/type**

Run: `pytest tests/safety/ -q && ruff check src/nexus/safety && mypy src/nexus/safety`
Expected: all pass, no ruff/mypy errors.

- [ ] **Step 6: Commit** (PowerShell)

```
git add src/nexus/safety/__init__.py src/nexus/config.py tests/safety/test_api_and_config.py
git commit -m "feat(safety): public API + config (scope_allowlist/audit_path/kill_sentinel)"
```

---

## Task 8: wire the 4 existing tools through the gateway

**Files:**
- Modify: `src/nexus/tools/nmap/tool.py`, `src/nexus/tools/http_probe/tool.py`, `src/nexus/tools/dir_brute/tool.py`, `src/nexus/tools/sqli_probe/tool.py`
- Create: `tests/safety/test_tool_wiring.py`

**Interfaces:**
- Consumes: `guard`, `Risk` (Task 7 public API).
- Produces: the 4 `@tool` functions now run the gateway pre-action. RECON for nmap/http_probe/dir_brute; ACTIVE for sqli_probe.

- [ ] **Step 1: Write the failing test** — `tests/safety/test_tool_wiring.py`

```python
import json

import nexus.safety.guard as g
import nexus.tools.http_probe.tool as http_tool
import nexus.tools.nmap.tool as nmap_tool


def _force_block(monkeypatch, tmp_path):
    # Make the gateway deny everything by using an empty allowlist.
    monkeypatch.setattr(g, "_runtime_params",
                        lambda: ((), tmp_path / "a.log", tmp_path / ".nexus-kill"))


def test_http_probe_blocked_does_not_hit_network(monkeypatch, tmp_path):
    _force_block(monkeypatch, tmp_path)
    called = {"hit": False}

    def fake_probe(url):
        called["hit"] = True
        return []

    monkeypatch.setattr(http_tool, "probe", fake_probe)
    # `http_probe` is a FunctionTool instance (from @tool), NOT a plain function.
    # FunctionTool stores the wrapped callable as `.func` — that IS our @guard
    # wrapper (since @guard sits directly above the function, below @tool). Call it
    # directly (sync, returns str) to exercise the guard without the framework's
    # async invocation machinery.
    out = http_tool.http_probe.func("http://evil.test/x")
    payload = json.loads(out)
    assert "blocked by policy" in payload["blocked"]
    assert called["hit"] is False  # network never touched


def test_nmap_blocked_does_not_scan(monkeypatch, tmp_path):
    _force_block(monkeypatch, tmp_path)
    called = {"hit": False}

    def fake_scan(target):
        called["hit"] = True
        return []

    monkeypatch.setattr(nmap_tool, "scan", fake_scan, raising=False)
    out = nmap_tool.nmap_quick_scan.func("evil.test")
    assert "blocked by policy" in json.loads(out)["blocked"]
    assert called["hit"] is False
```

> **Verified framework behavior (don't re-investigate):** `agent_framework._tools.FunctionTool` builds its JSON schema from `inspect.signature(func)` + `typing.get_type_hints(func)` (`_tools.py:383-385`). `functools.wraps` (used by `@guard`) copies `__wrapped__` (so `inspect.signature` follows through to the original `(url: str)`) and `__annotations__` (builtins `str/int/float` resolve fine), so the `@tool` schema is preserved with `@tool` on top of `@guard`. FunctionTool exposes the wrapped callable as **`.func`** — that is the chokepoint to call in tests. The existing tool tests (`tests/test_http_probe.py` etc.) test `core`/`rules`, never the `@tool` object, so adding `@guard` does not affect them.

- [ ] **Step 2: Run test, verify it fails**

Run: `pytest tests/safety/test_tool_wiring.py -q`
Expected: FAIL (the tools aren't guarded yet → `probe`/`scan` IS called, `blocked` key absent).

- [ ] **Step 3: Add `@guard` to each tool**

In each `tool.py`, import the gateway and add `@guard(...)` BELOW `@tool(...)` (so guard wraps the raw function). Example for `src/nexus/tools/http_probe/tool.py` — change the decorator stack:
```python
from nexus.safety import Risk, guard
...
@tool(approval_mode="never_require")
@guard(risk=Risk.RECON)
def http_probe(url: str) -> str:
    ...  # body unchanged
```
Apply:
- `nmap/tool.py` → `@guard(risk=Risk.RECON)` under `@tool(...)` on `nmap_quick_scan`.
- `http_probe/tool.py` → `@guard(risk=Risk.RECON)` on `http_probe`.
- `dir_brute/tool.py` → `@guard(risk=Risk.RECON)` on `dir_brute`.
- `sqli_probe/tool.py` → `@guard(risk=Risk.ACTIVE)` on `sqli_probe`.

Do NOT change any function body, signature, or `core.py`. Only add the import and the one decorator line per file.

- [ ] **Step 4: Run the wiring test, verify it passes**

Run: `pytest tests/safety/test_tool_wiring.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Run the EXISTING tool tests to confirm no regression**

Run: `pytest tests/test_http_probe.py tests/test_nmap_core.py tests/test_sqli_probe.py tests/test_dir_brute.py -q`
Expected: PASS. (If a pre-existing tool test calls the tool against `127.0.0.1` it should still pass since the lab is allow-listed; if a test uses a non-lab host and now gets blocked, that's a real interaction — report it as DONE_WITH_CONCERNS and list which test, do NOT weaken the gateway.)

- [ ] **Step 6: Full suite + lint + type**

Run: `pytest -q && ruff check . && mypy src`
Expected: all green (<60s). Report the literal output.

- [ ] **Step 7: Commit** (PowerShell)

```
git add src/nexus/tools/nmap/tool.py src/nexus/tools/http_probe/tool.py src/nexus/tools/dir_brute/tool.py src/nexus/tools/sqli_probe/tool.py tests/safety/test_tool_wiring.py
git commit -m "feat(safety): wire nmap/http_probe/dir_brute (RECON) + sqli_probe (ACTIVE) through @guard"
```

---

## Self-Review (plan author)

**Spec coverage (design doc → task):**
- D-001 (decorator chokepoint) → Task 6 (`guard`) + Task 8 (wiring). ✓
- D-002 (pipeline order + GuardError + blocked Finding) → Task 6 (`enforce`, decorator returns blocked JSON). ✓
- D-003 (scope default-deny, DNS-resolved, CIDR, empty→deny, dns-fail→deny) → Task 3. ✓
- D-004 (3 risk levels, HITL only EXPLOIT) → Task 1 + Task 6 (`decide_hitl_required` gate). ✓
- D-005 (HITL CLI prompt, non-tty→deny) → Task 5. ✓
- D-006 (JSONL append-only audit, schema, decisions allow/deny/approved) → Task 4 + Task 6 (audits every branch). ✓
- D-007 (kill-switch env+file) → Task 2 + Task 6 (stage 1). ✓
- D-008 (TOCTOU accepted) → Non-Goal, no task (documented). ✓
- Config keys (scope_allowlist/audit_path/kill_sentinel) → Task 7. ✓
- tool→Risk map (RECON×3, ACTIVE×1) → Task 8. ✓
- Public API (guard/Risk/GuardError) → Task 7. ✓

**Placeholder scan:** all code steps contain full code; no TBD/TODO. The one note in Task 6/Task 8 flags an environment-specific call detail (how `@tool` exposes the callable) with a concrete fallback (mirror `tests/test_http_probe.py`) — not a placeholder, an integration instruction.

**Type consistency:** `Decision(allowed, target_raw, target_resolved, reason)` consistent across Tasks 3/4/6. `resolve_and_check(target, allowlist)` signature consistent. `record(path, *, tool, target_raw, target_resolved, risk, decision, reason)` consistent Tasks 4/6. `enforce(*, tool_name, target, risk, allowlist, audit_path, kill_sentinel)` consistent. `guard(risk)` / `Risk` names consistent throughout. `_runtime_params()` (the patch seam) used in Tasks 6 and 8 tests consistently. `confirm(*, tool, target, risk)` consistent Tasks 5/6.

**Known integration risk (flagged for implementer, not a gap):** how `agent_framework`'s `@tool` exposes the wrapped callable for direct test invocation — Task 8 Step 1 note tells the implementer to mirror the existing `tests/test_http_probe.py` invocation pattern. The `_runtime_params()` indirection exists specifically so tests can patch CONFIG access without import-time coupling.
