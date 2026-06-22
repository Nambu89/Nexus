# Offensive Tools (xss_probe + command_injection) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add two pentest tools — `xss_probe` (reflected XSS, `Risk.ACTIVE`) and `command_injection` (proof-of-RCE with benign echo/sleep markers, `Risk.EXPLOIT` → HITL) — mirroring `sqli_probe`'s fuzz-per-parameter scaffold and routed through the safety gateway, then wire both into the WebAgent.

**Architecture:** Each tool = `src/nexus/tools/<tool>/{__init__.py, core.py, rules.py, payloads.py, tool.py}` + `tests/test_<tool>.py`. `core.py` reuses sqli_probe's pure scaffold (InjectionPoint, query/body extraction, request build/send → ResponseSnapshot, baseline + per-point loop); only the per-point detection and Finding builders differ. `tool.py` is `@tool` + `@guard(risk=...)` + best-effort persist + JSON-string serialize. Detection lives in pure `rules.py`.

**Tech Stack:** Python 3.12, httpx (sync `Client`, MockTransport-testable via `client=`), stdlib (`html`, `time`, `urllib.parse`, `dataclasses`), agent_framework `@tool`, `nexus.safety` gateway, `nexus.models.Finding`, pytest/ruff/mypy.

## Global Constraints

- **Design doc:** `docs/design/2026-06-22-offensive-tools-xss-cmdi.md` (D-001..D-006). Honor it.
- **Mirror `src/nexus/tools/sqli_probe/`** — same `core.py` scaffold (`InjectionPoint`, `_extract_query_points`, `_extract_body_points`, `_build_request_args`, `_send`, `probe`, `_probe_point`), same `tool.py` shape, same test style (`httpx.MockTransport` via `client=`). Do NOT reinvent the fuzz mechanics.
- **`@guard` goes BELOW `@tool`.** Import `from nexus.safety import Risk, guard`. xss_probe → `@guard(risk=Risk.ACTIVE)` + `@tool(approval_mode="never_require")`. command_injection → `@guard(risk=Risk.EXPLOIT)` + `@tool(approval_mode="always_require")`.
- **`core.probe` / `rules.py` are PURE** — never touch network/DB/LLM, never raise (graceful Finding on error). Persistence only in `tool.py` (best-effort `from nexus.storage import make_engine, save_many`).
- **`tool.py` return shape** (same as sqli_probe): `json.dumps({"target","method","count","by_severity","findings",[ "persist_error" ],[ "error" ]})`.
- **command_injection runs ONLY benign markers** (`echo <token>`, `sleep <N>`) — NEVER attacker-arbitrary commands (D-003).
- **Do NOT modify** `src/nexus/safety/`, `src/nexus/models/finding.py`, `src/nexus/storage/schema.py`.
- **owasp_ref** = `["A03:2021"]` for both.
- **Severity:** xss raw/attribute/script unescaped reflection = `high`; escaped reflection = `info`; absent = no Finding. command_injection confirmed (in-band token OR blind delay) = `critical`.
- **Tool-payload unit tests** add an autouse fixture neutralizing the gateway: `monkeypatch.setattr(nexus.safety.gateway, "enforce", lambda **k: None)`. PLUS one real HITL-path test for command_injection (non-tty → blocked; `confirm`→True → proceeds).
- **Verify:** `pytest -q && ruff check . && mypy src/nexus/tools/<tool>` (<60s). `mypy src` has 4 PRE-EXISTING errors (nmap/sqli core) — not from this slice.
- **Commits via PowerShell** (bash_gate gates Bash git). End commit messages with a blank line then `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- **`tests/` is a package.** Tool tests import `from nexus.tools.<tool> import <tool>` and the core/rules modules directly.

### Shared scaffold (identical to sqli_probe/core.py — copy, change only marked parts)
Both `core.py` files copy these verbatim from `src/nexus/tools/sqli_probe/core.py`: `DEFAULT_TIMEOUT = 30.0`, `MAX_BODY_BYTES`, `@dataclass InjectionPoint`, `_extract_query_points`, `_extract_body_points`, `_build_request_args`, `_send` (returns `ResponseSnapshot` imported from the tool's own `rules.py`), and the `probe(...)` driver (baseline + `for point in all_points: findings.extend(_probe_point(...))`). What DIFFERS per tool: the imports from `payloads`/`rules`, the `_probe_point` body, and the `_finding_*` builders. The `probe` signature differs only in extra params (cmdi adds `time_threshold`/`sleep_duration`; xss has none beyond the common ones).

---

## Task 1: `xss_probe` (reflected XSS, Risk.ACTIVE)

**Files:**
- Create: `src/nexus/tools/xss_probe/{__init__.py, payloads.py, rules.py, core.py, tool.py}`
- Test: `tests/test_xss_probe.py`

**Interfaces:**
- Produces: `xss_probe.core.probe(url, *, method="GET", body=None, timeout=30.0, client=None) -> list[Finding]`; `xss_probe.rules.{ResponseSnapshot, classify_reflection(body, payload) -> str}`; `xss_probe.payloads.{XSS_CONTEXTS, render_payload(template, marker), new_marker()}`; the `@tool` `xss_probe(url, method="GET", body_json=None) -> str`.

- [ ] **Step 1: Write `tests/test_xss_probe.py` (failing)**

```python
"""Tests de nexus.tools.xss_probe."""
from __future__ import annotations

import importlib
import json

import httpx
import pytest

from nexus.tools.xss_probe import core as xss_core
from nexus.tools.xss_probe.payloads import XSS_CONTEXTS, render_payload
from nexus.tools.xss_probe.rules import ResponseSnapshot, classify_reflection
from nexus.tools.xss_probe import xss_probe

tool_module = importlib.import_module("nexus.tools.xss_probe.tool")


@pytest.fixture(autouse=True)
def _bypass_gateway(monkeypatch):
    import nexus.safety.gateway as _gw
    monkeypatch.setattr(_gw, "enforce", lambda **k: None)


# --- rules (pure) ---
def test_classify_unescaped():
    assert classify_reflection("<x><nxss1>!", "<nxss1>") == "unescaped"


def test_classify_escaped():
    assert classify_reflection("&lt;nxss1&gt; safe", "<nxss1>") == "escaped"


def test_classify_absent():
    assert classify_reflection("nothing here", "<nxss1>") == "absent"


def test_three_contexts_exist():
    names = {c[0] for c in XSS_CONTEXTS}
    assert names == {"raw_html", "attribute", "script"}


def test_render_payload_inserts_marker():
    out = render_payload("<{marker}>", "nxssAB")
    assert out == "<nxssAB>"


# --- core (mocked network) ---
def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_probe_detects_unescaped_reflection():
    def handler(request: httpx.Request) -> httpx.Response:
        # Reflect the raw query value back unescaped.
        val = request.url.params.get("q", "")
        return httpx.Response(200, text=f"<html>results for {val}</html>")

    findings = xss_core.probe("http://127.0.0.1:3000/s?q=hi", client=_client(handler))
    assert any(f.severity == "high" for f in findings)
    assert all(f.tool == "xss_probe" for f in findings)


def test_probe_escaped_is_info_not_high():
    import html as _html

    def handler(request: httpx.Request) -> httpx.Response:
        val = request.url.params.get("q", "")
        return httpx.Response(200, text=f"<html>{_html.escape(val)}</html>")

    findings = xss_core.probe("http://127.0.0.1:3000/s?q=hi", client=_client(handler))
    assert any(f.severity == "info" for f in findings)   # emitió un Finding info
    assert all(f.severity != "high" for f in findings)   # ninguno high


def test_probe_no_reflection_no_findings():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>static</html>")

    assert xss_core.probe("http://127.0.0.1:3000/s?q=hi", client=_client(handler)) == []


# --- tool wrapper ---
def test_tool_returns_json_shape(monkeypatch):
    monkeypatch.setattr(tool_module, "probe", lambda *a, **k: [])
    out = json.loads(xss_probe.func("http://127.0.0.1:3000/s?q=hi"))
    assert out["count"] == 0
    assert out["findings"] == []
    assert out["target"] == "http://127.0.0.1:3000/s?q=hi"
```

- [ ] **Step 2: Run → FAIL**

Run: `pytest tests/test_xss_probe.py -q`
Expected: FAIL (ModuleNotFoundError nexus.tools.xss_probe).

- [ ] **Step 3: Create `payloads.py`, `rules.py`, `__init__.py`**

`src/nexus/tools/xss_probe/__init__.py`:
```python
"""xss_probe: detección de XSS reflejado (Risk.ACTIVE)."""
from nexus.tools.xss_probe.tool import xss_probe

__all__ = ["xss_probe"]
```

`src/nexus/tools/xss_probe/payloads.py`:
```python
"""Payloads de xss_probe: un marcador único por ejecución reflejado en 3 contextos."""
from __future__ import annotations

import secrets

# (nombre_contexto, plantilla con {marker}). Cada plantilla incluye caracteres
# que una app segura escaparía; si sobreviven crudos => XSS reflejado.
XSS_CONTEXTS: list[tuple[str, str]] = [
    ("raw_html", "<{marker}>"),
    ("attribute", '"{marker}"'),
    ("script", "';{marker};'"),
]


def new_marker() -> str:
    """Marcador único alfanumérico (sin caracteres especiales propios)."""
    return "nxss" + secrets.token_hex(4)


def render_payload(template: str, marker: str) -> str:
    return template.format(marker=marker)
```

`src/nexus/tools/xss_probe/rules.py`:
```python
"""Reglas puras de xss_probe. Sin red, sin DB."""
from __future__ import annotations

import html
from dataclasses import dataclass


@dataclass(frozen=True)
class ResponseSnapshot:
    status: int
    length: int
    elapsed_seconds: float
    body: str


def classify_reflection(body: str, payload: str) -> str:
    """'unescaped' si el payload aparece crudo; 'escaped' si solo su forma
    HTML-encoded aparece; 'absent' si no aparece."""
    if payload in body:
        return "unescaped"
    if html.escape(payload) in body:
        return "escaped"
    return "absent"
```

- [ ] **Step 4: Create `core.py`** (copy sqli scaffold; replace detection + builders)

`src/nexus/tools/xss_probe/core.py` — copy `DEFAULT_TIMEOUT`, `MAX_BODY_BYTES`, `InjectionPoint`, `_extract_query_points`, `_extract_body_points`, `_build_request_args`, `_send` from `sqli_probe/core.py` verbatim (changing the `rules` import to this tool's). Then:

```python
# (top imports — mirror sqli_probe/core.py but:)
from nexus.tools.xss_probe.payloads import XSS_CONTEXTS, new_marker, render_payload
from nexus.tools.xss_probe.rules import ResponseSnapshot, classify_reflection

_OWASP = ["A03:2021"]
_REMEDIATION = (
    "Aplicar output encoding contextual (HTML/attr/JS) sobre todo input "
    "reflejado y una Content-Security-Policy restrictiva."
)


def _finding(target, point, context, payload, severity, body_sample) -> Finding:
    return Finding(
        tool="xss_probe",
        category="web",
        severity=severity,
        title=f"XSS reflejado ({context}) en parámetro '{point.name}'",
        description=(
            f"El parámetro '{point.name}' ({point.location}) de {target} refleja "
            f"un marcador inyectado en contexto {context} "
            + ("sin escapar (explotable)." if severity == "high"
               else "pero escapado (informativo).")
        ),
        target=target,
        evidence=f"Payload: {payload}\nContexto: {context}\nSnippet: {body_sample[:300]}",
        remediation=_REMEDIATION,
        owasp_ref=_OWASP,
        raw_output={"context": context, "param": point.name,
                    "location": point.location, "payload": payload,
                    "escaped": severity != "high"},
    )


def _probe_point(client, *, method, base_url, query_points, body, point, target) -> list[Finding]:
    """Inyecta el marcador en 3 contextos; emite un Finding con el peor veredicto."""
    marker = new_marker()
    worst: tuple[str, str, str] | None = None  # (severity_rank, context, payload)
    body_sample = ""
    for context, template in XSS_CONTEXTS:
        payload = render_payload(template, marker)
        new_url, new_body = _build_request_args(
            base_url=base_url, query_points=query_points, body=body,
            inject=point, payload=payload)
        resp = _send(client, method=method, url=new_url, body=new_body)
        verdict = classify_reflection(resp.body, payload)
        if verdict == "unescaped":
            return [_finding(target, point, context, payload, "high", resp.body)]
        if verdict == "escaped" and worst is None:
            worst = (context, payload, resp.body)
    if worst is not None:
        context, payload, body_sample = worst
        return [_finding(target, point, context, payload, "info", body_sample)]
    return []
```

And the `probe(...)` driver: copy sqli's `probe` but (a) drop `time_threshold`/`sleep_duration` params, (b) the baseline call is unchanged, (c) the per-point call is `_probe_point(client, method=method, base_url=base_url, query_points=query_points, body=body, point=point, target=target_canonical)` (no baseline/threshold args). Keep the `owns_client` open/close and the `__NEVER_MATCH__` baseline trick (baseline is sent but xss doesn't compare against it — still send it to mirror, or skip; simplest: skip baseline for xss since reflection is absolute, not differential). **Decision: xss `probe` does NOT need a baseline** — remove the baseline block; loop points directly.

- [ ] **Step 5: Create `tool.py`** (mirror sqli_probe/tool.py)

`src/nexus/tools/xss_probe/tool.py`:
```python
"""Wrapper @tool de xss_probe."""
from __future__ import annotations

import json
from collections import Counter
from typing import Any

from agent_framework import tool

from nexus.models.finding import Finding
from nexus.safety import Risk, guard
from nexus.storage import make_engine, save_many
from nexus.tools.xss_probe.core import probe


def _count_by_severity(findings: list[Finding]) -> dict[str, int]:
    return dict(Counter(f.severity for f in findings))


@tool(approval_mode="never_require")
@guard(risk=Risk.ACTIVE)
def xss_probe(url: str, method: str = "GET", body_json: str | None = None) -> str:
    """Detecta XSS reflejado fuzzeando query params + campos string del body JSON.

    USO SÓLO EN LAB AISLADO.

    Args:
        url: URL del target (con query string opcional).
        method: "GET" o "POST".
        body_json: body JSON como STRING. None/"" = sin body.
    """
    body: dict[str, Any] | None = None
    if body_json:
        try:
            parsed = json.loads(body_json)
            if isinstance(parsed, dict):
                body = parsed
        except json.JSONDecodeError as ex:
            return json.dumps({"target": url, "method": method, "count": 0,
                               "findings": [], "error": f"body_json inválido: {ex}"},
                              ensure_ascii=False)
    try:
        findings = probe(url, method=method, body=body)
    except Exception as ex:  # noqa: BLE001
        return json.dumps({"target": url, "method": method, "count": 0,
                           "findings": [], "error": f"{type(ex).__name__}: {ex}"},
                          ensure_ascii=False)

    persist_error: str | None = None
    if findings:
        try:
            save_many(make_engine(), findings)
        except Exception as ex:  # noqa: BLE001
            persist_error = f"{type(ex).__name__}: {ex}"

    payload: dict[str, Any] = {
        "target": url, "method": method.upper(), "count": len(findings),
        "by_severity": _count_by_severity(findings),
        "findings": [f.to_dict() for f in findings]}
    if persist_error:
        payload["persist_error"] = persist_error
    return json.dumps(payload, ensure_ascii=False)
```

- [ ] **Step 6: Run → PASS**

Run: `pytest tests/test_xss_probe.py -q`
Expected: PASS (all xss tests). If a test fails, fix per the design's severity rules (do not weaken).

- [ ] **Step 7: Lint/type + commit** (PowerShell for git)

Run: `ruff check src/nexus/tools/xss_probe tests/test_xss_probe.py && mypy src/nexus/tools/xss_probe`
Expected: clean.
```
git add src/nexus/tools/xss_probe tests/test_xss_probe.py
git commit -m "feat(tools): xss_probe (reflected XSS, Risk.ACTIVE) through gateway"
```

---

## Task 2: `command_injection` (proof-of-RCE, Risk.EXPLOIT)

**Files:**
- Create: `src/nexus/tools/command_injection/{__init__.py, payloads.py, rules.py, core.py, tool.py}`
- Test: `tests/test_command_injection.py`

**Interfaces:**
- Produces: `command_injection.core.probe(url, *, method="GET", body=None, time_threshold=4.0, sleep_duration=5, timeout=30.0, client=None) -> list[Finding]`; `command_injection.rules.{ResponseSnapshot, detect_inband(body, token) -> bool, detect_blind(baseline, timed, threshold) -> bool}`; `command_injection.payloads.{SEPARATORS, render_inband(sep, token), render_blind(sep, n), new_token()}`; the `@tool` `command_injection(url, method="GET", body_json=None, time_threshold=4.0, sleep_duration=5) -> str`.

- [ ] **Step 1: Write `tests/test_command_injection.py` (failing)**

```python
"""Tests de nexus.tools.command_injection."""
from __future__ import annotations

import importlib
import json

import httpx
import pytest

from nexus.tools.command_injection import core as cmdi_core
from nexus.tools.command_injection.payloads import SEPARATORS, render_blind, render_inband
from nexus.tools.command_injection.rules import (
    ResponseSnapshot,
    detect_blind,
    detect_inband,
)
from nexus.tools.command_injection import command_injection

tool_module = importlib.import_module("nexus.tools.command_injection.tool")


@pytest.fixture(autouse=True)
def _bypass_gateway(monkeypatch):
    import nexus.safety.gateway as _gw
    monkeypatch.setattr(_gw, "enforce", lambda **k: None)


# --- rules (pure) ---
def test_detect_inband_marker_present():
    assert detect_inband("output: CMDIab42 done", "CMDIab42") is True


def test_detect_inband_reflection_absent():
    # La app refleja el literal sin computar la aritmética -> NO dispara.
    assert detect_inband("echo CMDIab$((6*7))", "CMDIab42") is False


def test_detect_blind_slow_when_baseline_fast():
    base = ResponseSnapshot(200, 10, 0.1, "")
    timed = ResponseSnapshot(200, 10, 5.2, "")
    assert detect_blind(base, timed, threshold_seconds=4.0) is True


def test_detect_blind_false_when_baseline_slow():
    base = ResponseSnapshot(200, 10, 2.0, "")
    timed = ResponseSnapshot(200, 10, 5.2, "")
    assert detect_blind(base, timed, threshold_seconds=4.0) is False


def test_separators_nonempty():
    assert len(SEPARATORS) >= 4
    assert render_inband(";", "TOK").endswith("TOK") or "TOK" in render_inband(";", "TOK")
    assert "sleep" in render_blind(";", 5)


# --- core (mocked) ---
def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_probe_detects_inband_rce():
    def handler(request: httpx.Request) -> httpx.Response:
        # Simula un shell que ejecutó `echo <expr>`: computa $((6*7)) -> 42.
        val = request.url.params.get("host", "")
        out = val
        if "echo " in val:
            out = val.split("echo ", 1)[1]
        out = out.replace("$((6*7))", "42")  # el shell resuelve la aritmética
        return httpx.Response(200, text=f"PING {out}")

    findings = cmdi_core.probe("http://127.0.0.1:8081/p?host=127.0.0.1",
                               client=_client(handler))
    assert any(f.severity == "critical" for f in findings)
    assert all(f.tool == "command_injection" for f in findings)


def test_probe_reflection_only_is_not_rce():
    # App que SOLO refleja el input (sin shell): el literal $((6*7)) vuelve crudo,
    # nunca el producto 42 -> NO debe reportar RCE (fix del falso positivo).
    def handler(request: httpx.Request) -> httpx.Response:
        val = request.url.params.get("host", "")
        return httpx.Response(200, text=f"PING {val}")  # reflexión verbatim

    assert cmdi_core.probe("http://127.0.0.1:8081/p?host=127.0.0.1",
                           client=_client(handler)) == []


def test_probe_no_injection_no_findings():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="PING ok")

    assert cmdi_core.probe("http://127.0.0.1:8081/p?host=127.0.0.1",
                           client=_client(handler)) == []


# --- tool wrapper ---
def test_tool_returns_json_shape(monkeypatch):
    monkeypatch.setattr(tool_module, "probe", lambda *a, **k: [])
    out = json.loads(command_injection.func("http://127.0.0.1:8081/p?host=1"))
    assert out["count"] == 0 and out["findings"] == []
```

- [ ] **Step 2: Run → FAIL**

Run: `pytest tests/test_command_injection.py -q`
Expected: FAIL (module missing).

- [ ] **Step 3: Create `payloads.py`, `rules.py`, `__init__.py`**

`src/nexus/tools/command_injection/__init__.py`:
```python
"""command_injection: proof-of-RCE benigno (Risk.EXPLOIT)."""
from nexus.tools.command_injection.tool import command_injection

__all__ = ["command_injection"]
```

`src/nexus/tools/command_injection/payloads.py`:
```python
"""Payloads de command_injection: separadores + marcador benigno (echo/sleep)."""
from __future__ import annotations

import secrets

# Separadores de comando shell. Cada uno se prueba in-band y blind.
SEPARATORS: list[str] = [";", "|", "&&", "&", "$(", "`"]


# Aritmética que solo un SHELL resuelve. Una app que refleja el input NO puede
# producir el producto, así distinguimos ejecución real de simple reflexión.
_ARITH = (6, 7)  # $((6*7)) -> 42


def new_token() -> str:
    return "CMDI" + secrets.token_hex(3)


def render_inband(sep: str, token: str) -> str:
    """Payload `echo <token>$((6*7))`: un shell produce `<token>42`."""
    a, b = _ARITH
    expr = f"{token}$(({a}*{b}))"
    if sep == "$(":
        return f"$(echo {expr})"
    if sep == "`":
        return f"`echo {expr}`"
    return f"{sep} echo {expr}"


def expected_marker(token: str) -> str:
    """Lo que aparece en la respuesta SOLO si el shell evaluó la aritmética."""
    a, b = _ARITH
    return f"{token}{a * b}"


def render_blind(sep: str, n: int) -> str:
    """Construye un payload que ejecuta `sleep <n>` tras el separador."""
    if sep == "$(":
        return f"$(sleep {n})"
    if sep == "`":
        return f"`sleep {n}`"
    return f"{sep} sleep {n}"
```

`src/nexus/tools/command_injection/rules.py`:
```python
"""Reglas puras de command_injection. Sin red, sin DB."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ResponseSnapshot:
    status: int
    length: int
    elapsed_seconds: float
    body: str


def detect_inband(body: str, expected: str) -> bool:
    """True si el MARCADOR COMPUTADO (token+producto, p.ej. 'CMDIab42') aparece.

    Recibe `expected = payloads.expected_marker(token)`, NO el token solo: una app
    que se limita a reflejar el input devuelve `<token>$((6*7))` (literal), no el
    producto `<token>42`, así que la simple reflexión NO dispara (evita falso
    positivo de RCE)."""
    return expected in body


def detect_blind(baseline: ResponseSnapshot, timed: ResponseSnapshot,
                 *, threshold_seconds: float) -> bool:
    """True si el sleep inyectado tardó > umbral con baseline rápido (<1s)."""
    if baseline.elapsed_seconds >= 1.0:
        return False
    return timed.elapsed_seconds >= threshold_seconds
```

- [ ] **Step 4: Create `core.py`** (copy sqli scaffold; replace detection + builders)

`src/nexus/tools/command_injection/core.py` — copy `DEFAULT_TIMEOUT`, `MAX_BODY_BYTES`, `InjectionPoint`, `_extract_query_points`, `_extract_body_points`, `_build_request_args`, `_send` from `sqli_probe/core.py` verbatim (importing `ResponseSnapshot` from this tool's `rules.py`). Then:

```python
from nexus.tools.command_injection.payloads import (
    SEPARATORS, expected_marker, new_token, render_blind, render_inband)
from nexus.tools.command_injection.rules import (
    ResponseSnapshot, detect_blind, detect_inband)

_OWASP = ["A03:2021"]
_REMEDIATION = (
    "No pasar input del usuario a un shell. Usar APIs sin shell "
    "(p.ej. subprocess con lista de args y shell=False) y allow-list de valores."
)


def _finding_inband(target, point, payload, token, body_sample) -> Finding:
    return Finding(
        tool="command_injection", category="web", severity="critical",
        title=f"Command Injection (in-band) en parámetro '{point.name}'",
        description=(f"El parámetro '{point.name}' ({point.location}) de {target} "
                     "ejecutó un `echo` inyectado: el token benigno se refleja en "
                     "la respuesta. RCE confirmada (proof-of-exploit benigno)."),
        target=target,
        evidence=f"Payload: {payload}\nToken esperado: {token}\nSnippet: {body_sample[:300]}",
        remediation=_REMEDIATION, owasp_ref=_OWASP,
        raw_output={"technique": "in-band", "param": point.name,
                    "location": point.location, "payload": payload, "token": token})


def _finding_blind(target, point, payload, baseline_elapsed, timed_elapsed, threshold) -> Finding:
    return Finding(
        tool="command_injection", category="web", severity="critical",
        title=f"Command Injection (blind/time-based) en parámetro '{point.name}'",
        description=(f"El parámetro '{point.name}' ({point.location}) de {target} "
                     "indujo un delay proporcional a un `sleep` inyectado. RCE "
                     "ciega confirmada por timing."),
        target=target,
        evidence=(f"Payload: {payload}\nBaseline: {baseline_elapsed:.2f}s\n"
                  f"Payload: {timed_elapsed:.2f}s (threshold={threshold}s)"),
        remediation=_REMEDIATION, owasp_ref=_OWASP,
        raw_output={"technique": "blind", "param": point.name,
                    "location": point.location, "payload": payload,
                    "baseline_elapsed": baseline_elapsed, "timed_elapsed": timed_elapsed,
                    "threshold": threshold})


def _probe_point(client, *, method, base_url, query_points, body, point, target,
                 baseline, time_threshold, sleep_duration) -> list[Finding]:
    out: list[Finding] = []
    # in-band: echo <token>$((6*7)) -> el shell produce <token>42 (reflexión no)
    for sep in SEPARATORS:
        token = new_token()
        payload = render_inband(sep, token)
        expected = expected_marker(token)
        new_url, new_body = _build_request_args(
            base_url=base_url, query_points=query_points, body=body,
            inject=point, payload=payload)
        resp = _send(client, method=method, url=new_url, body=new_body)
        if detect_inband(resp.body, expected):
            out.append(_finding_inband(target, point, payload, expected, resp.body))
            break
    # blind: sleep (only if baseline fast)
    if not out and baseline.elapsed_seconds < 1.0:
        for sep in SEPARATORS:
            payload = render_blind(sep, sleep_duration)
            new_url, new_body = _build_request_args(
                base_url=base_url, query_points=query_points, body=body,
                inject=point, payload=payload)
            resp = _send(client, method=method, url=new_url, body=new_body)
            if detect_blind(baseline, resp, threshold_seconds=time_threshold):
                out.append(_finding_blind(target, point, payload,
                                          baseline.elapsed_seconds, resp.elapsed_seconds,
                                          time_threshold))
                break
    return out
```

The `probe(...)` driver: copy sqli's `probe` verbatim (it already has `time_threshold`/`sleep_duration` params + the baseline + the per-point loop calling `_probe_point(... baseline=baseline, time_threshold=time_threshold, sleep_duration=sleep_duration)`). Only change the imports + the fact `_probe_point` signature here matches (drop nothing). Keep the baseline block (cmdi blind needs it).

- [ ] **Step 5: Create `tool.py`** (mirror sqli_probe/tool.py exactly, with EXPLOIT guard)

`src/nexus/tools/command_injection/tool.py` — identical structure to sqli_probe/tool.py (the full body-parse + probe + persist + serialize), but:
```python
from nexus.safety import Risk, guard
from nexus.tools.command_injection.core import probe
...
@tool(approval_mode="always_require")
@guard(risk=Risk.EXPLOIT)
def command_injection(url: str, method: str = "GET", body_json: str | None = None,
                      time_threshold: float = 4.0, sleep_duration: int = 5) -> str:
    """Prueba RCE (in-band echo + blind sleep) con marcador benigno. EXPLOIT → HITL.
    USO SÓLO EN LAB AISLADO. (Args: url, method, body_json STRING, time_threshold, sleep_duration.)"""
    # body_json parse (same as sqli/xss), then:
    #   findings = probe(url, method=method, body=body, time_threshold=time_threshold, sleep_duration=sleep_duration)
    # persist best-effort, serialize to the standard JSON shape.
```
Copy the exact body-parse + try/except + persist + serialize from `src/nexus/tools/sqli_probe/tool.py`, changing only the decorators, the import, and passing `time_threshold`/`sleep_duration` to `probe`.

- [ ] **Step 6: Run → PASS**

Run: `pytest tests/test_command_injection.py -q`
Expected: PASS.

- [ ] **Step 7: Lint/type + commit** (PowerShell)

Run: `ruff check src/nexus/tools/command_injection tests/test_command_injection.py && mypy src/nexus/tools/command_injection`
Expected: clean.
```
git add src/nexus/tools/command_injection tests/test_command_injection.py
git commit -m "feat(tools): command_injection (proof-of-RCE, Risk.EXPLOIT/HITL)"
```

---

## Task 3: WebAgent wiring + HITL integration test

**Files:**
- Modify: `src/nexus/agents/web.py` (add 2 tools to the `tools=[...]` list + optional INSTRUCTIONS line)
- Test: `tests/test_command_injection_hitl.py`

**Interfaces:**
- Consumes: the two `@tool` objects (Task 1, 2); the real gateway.
- Produces: WebAgent registers both tools; an end-to-end HITL test for command_injection.

- [ ] **Step 1: Read `src/nexus/agents/web.py`** to find the `tools=[...]` list in `build_web_agent` and the imports.

- [ ] **Step 2: Write the HITL integration test (failing)** — `tests/test_command_injection_hitl.py`

```python
"""El path EXPLOIT->HITL del gateway para command_injection (target en allowlist)."""
from __future__ import annotations

import json

import httpx
import pytest

import nexus.safety.hitl as hitl
import nexus.tools.command_injection.tool as cmdi_tool
from nexus.tools.command_injection import command_injection


def _client_inband(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_exploit_denied_without_tty(monkeypatch):
    # Real gateway, allowlisted lab target, non-tty -> HITL denies -> blocked JSON.
    monkeypatch.setattr(hitl.sys.stdin, "isatty", lambda: False)
    out = json.loads(command_injection.func("http://127.0.0.1:8081/p?host=1"))
    assert "blocked by policy" in out["blocked"]


def test_exploit_proceeds_when_confirmed(monkeypatch):
    # Approve HITL and stub the network so probe finds the in-band token.
    import nexus.safety.gateway as g
    monkeypatch.setattr(g, "confirm", lambda **k: True)

    def handler(request: httpx.Request) -> httpx.Response:
        val = request.url.params.get("host", "")
        out = val.split("echo ", 1)[1] if "echo " in val else val
        return httpx.Response(200, text=f"PING {out}")

    monkeypatch.setattr(cmdi_tool, "probe",
                        lambda url, **k: __import__("nexus.tools.command_injection.core",
                        fromlist=["probe"]).probe(url, client=_client_inband(handler), **k))
    out = json.loads(command_injection.func("http://127.0.0.1:8081/p?host=127.0.0.1"))
    assert "blocked" not in out
    assert out["count"] >= 1
```

> Note: `127.0.0.1:8081` is in `CONFIG.scope_allowlist` (lab DVWA). `127.0.0.1` resolves locally (no network). The first test exercises the real `enforce` → scope passes → HITL (non-tty) denies. The second patches `confirm`→True so the pipeline proceeds to the (stubbed) probe. If wiring the stubbed client through is awkward, simplify the second test to patch `cmdi_tool.probe` to return one fake critical Finding and assert it is NOT blocked when `confirm`→True.

- [ ] **Step 3: Run → FAIL** (test file new; may pass partially — confirm the deny test fails first if guard not reached, then implement wiring).

Run: `pytest tests/test_command_injection_hitl.py -q`
Expected: the deny test should already PASS (command_injection is guarded from Task 2). The proceed test drives the confirm path. Fix until both pass.

- [ ] **Step 4: Wire both tools into WebAgent** — `src/nexus/agents/web.py`

Add imports `from nexus.tools.xss_probe import xss_probe` and `from nexus.tools.command_injection import command_injection`, and add both to the `tools=[...]` list in `build_web_agent` (next to `sqli_probe`). Optionally add one INSTRUCTIONS sentence noting xss_probe (reflected XSS) and command_injection (RCE, requires approval). Change ONLY the tools list (+ optional instructions text). Do not alter routing/handoff.

- [ ] **Step 5: Confirm WebAgent still builds**

Run: `pytest tests/test_fase2_agents.py -q`
Expected: PASS (the agent-construction tests still pass with 2 extra tools).

- [ ] **Step 6: Full suite + lint + commit** (PowerShell)

Run: `pytest -q && ruff check . && mypy src/nexus/tools/xss_probe src/nexus/tools/command_injection`
Expected: all green (<60s for lint/type; suite ~90s). Report literal output.
```
git add src/nexus/agents/web.py tests/test_command_injection_hitl.py
git commit -m "feat(tools): wire xss_probe + command_injection into WebAgent + HITL e2e test"
```

---

## Self-Review (plan author)

**Spec coverage (design D-NNN → task):**
- D-001 xss_probe ACTIVE, 3 contexts, severity → Task 1. ✓
- D-002 command_injection EXPLOIT, in-band+blind → Task 2. ✓
- D-003 benign markers only (echo/sleep, no arbitrary cmd) → Task 2 payloads. ✓
- D-004 tool-pattern + Finding + JSON shape → Tasks 1,2. ✓
- D-005 WebAgent wiring → Task 3. ✓
- D-006 MockTransport tests + gateway-bypass fixture + real HITL test → Tasks 1,2 (bypass) + Task 3 (HITL). ✓

**Placeholder scan:** code steps carry full code for payloads/rules/tool/tests; core.py steps give the differing parts in full + an explicit "copy these named functions verbatim from sqli_probe/core.py" for the shared scaffold (concrete source, not a placeholder). The `tool.py` for cmdi says "copy sqli_probe/tool.py body changing X" — concrete transformation.

**Type consistency:** `ResponseSnapshot(status,length,elapsed_seconds,body)` consistent (each tool defines its own, same fields). `probe` signatures: xss `(url,*,method,body,timeout,client)`; cmdi adds `time_threshold,sleep_duration`. `_probe_point` xss has no baseline/threshold; cmdi has baseline+threshold+sleep_duration — matches each `probe` driver. `classify_reflection(body,payload)->str`, `detect_inband(body,token)->bool`, `detect_blind(baseline,timed,*,threshold_seconds)->bool` consistent between tests and impl. `@tool` invoked via `.func` in tests (FunctionTool), matching the gateway slice. `xss_probe`/`command_injection` public names consistent.
