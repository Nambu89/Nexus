---
version: alpha
name: offensive-tools-xss-cmdi
description: Diseño de dos tools ofensivas nuevas en src/nexus/tools/ siguiendo el tool-pattern canónico y enrutadas por el safety-gateway — xss_probe (reflected XSS, Risk.ACTIVE, autónoma) y command_injection (proof-of-RCE con marcador benigno echo/sleep, Risk.EXPLOIT, dispara HITL). Mirror exacto de sqli_probe (core puro fuzz-por-parámetro + rules deterministas + payloads + tool.py @tool/@guard/persist), validando el gateway end-to-end con un caso EXPLOIT real.
status: draft
date: 2026-06-22
owner: system-architect
---

# Offensive Tools Slice — xss_probe (ACTIVE) + command_injection (EXPLOIT)

## Overview

Nexus necesita dos tools ofensivas web que cierren el "slice ofensivo" de la Fase 2 y, de paso, ejerciten el safety-gateway de extremo a extremo. `xss_probe` detecta **XSS reflejado** inyectando un marcador único en tres contextos de reflexión (raw-HTML, atributo, script) y reportando cuando el marcador se refleja **sin escapar**; es una probe de detección no-destructiva, autónoma, etiquetada `{risk.active}`. `command_injection` **prueba RCE** inyectando separadores de comando + un marcador benigno (`echo <token>` in-band, `sleep N` blind) y detectando el token o el delay; como ejecuta un comando en el target es `{risk.exploit}` y por tanto **cada intento pasa por el prompt HITL del gateway**. Ambas siguen el `{pattern.tool}` calcado de `{ref.sqli_probe}`. El resultado deseado: dos tools robustas, testeables sin red, normalizadas a `{model.finding}`, persistidas best-effort, cableadas en el WebAgent, y una validación viva de que el camino EXPLOIT→HITL del gateway funciona.

## Goals

- Implementar `src/nexus/tools/xss_probe/` con la estructura `{pattern.tool}` (`__init__.py`, `core.py`, `tool.py`, `rules.py`, `payloads.py`).
- Implementar `src/nexus/tools/command_injection/` con la misma estructura `{pattern.tool}`.
- `xss_probe` decorada `@tool` + `{decorator.guard_active}`: detección de XSS reflejado por reflexión de marcador único en tres contextos; severidad determinista por contexto (ver `{xss.severity}`); `owasp_ref` `{owasp.a03}`.
- `command_injection` decorada `@tool` + `{decorator.guard_exploit}`: proof-of-RCE in-band (echo) + blind (sleep), severidad `critical` en RCE confirmada; `owasp_ref` `{owasp.a03}`.
- Ambas tools fuzzean **un parámetro a la vez**: todos los query params + todos los campos string top-level del body JSON, mirror de `{ref.sqli_probe}`.
- Salida normalizada a `{model.finding}` y persistida best-effort vía `from nexus.storage import make_engine, save_many`.
- `tool.py` devuelve la misma forma JSON-string que `{ref.sqli_probe}`: `target / method / count / by_severity / findings` (+ `error` / `persist_error`).
- Registrar ambas tools en la lista `tools=[...]` del WebAgent (`src/nexus/agents/web.py`), cambio mínimo.
- Tests con red mockeada (`httpx.MockTransport` vía el parámetro `client=` de `core.probe`), gateway neutralizado por fixture en los tests de payload, **más** un test del camino HITL real para `command_injection`.

## Non-Goals

- **NO** weaponized RCE: `command_injection` ejecuta SÓLO marcadores benignos (`echo`/`sleep`), nunca comandos arbitrarios del atacante (ver `{decision.d003}`). La extensión post-aprobación con comando opcional queda **fuera de scope**.
- **NO** nuevos agentes ni cambios de routing/handoff: el único cambio en agentes es añadir dos entradas a la lista `tools=[...]` del WebAgent (ver `{decision.d005}`).
- **NO** cambios en el gateway (`src/nexus/safety/`) ni en el schema de findings (`src/nexus/models/finding.py`, `src/nexus/storage/schema.py`): este slice consume ambos tal cual, no los modifica.
- **NO** otras clases de vulnerabilidad en este slice (sin SSTI, sin XXE, sin SSRF, sin stored/DOM XSS — solo reflected XSS y command injection).
- **NO** fuzzing recursivo de bodies JSON anidados: solo campos string top-level, idéntica decisión consciente que `{ref.sqli_probe}` (extensible en v2).
- **NO** detección de XSS almacenado (stored) ni basado en DOM: solo reflejado en la respuesta inmediata.

## Context / Constraints

Tokens canónicos (toda referencia `{...}` del doc resuelve aquí):

| Token | Valor / Significado |
|---|---|
| `{pattern.tool}` | El tool-pattern canónico: `src/nexus/tools/<tool>/{__init__.py,core.py,tool.py,rules.py(+payloads.py)}` + `tests/test_<tool>.py`; `core.py` lógica pura (target→`list[Finding]`, nunca lanza), `rules.py` reglas deterministas (dicts+regex, sin IO), `tool.py` wrapper `@tool`+`@guard`+persist+serialize. Fuente: `.claude/skills/tool-pattern/SKILL.md`. |
| `{ref.sqli_probe}` | `src/nexus/tools/sqli_probe/` — la tool existente más cercana; `core.py` fuzzea cada query param + cada campo string top-level del body JSON, uno a la vez; `tool.py` es `@tool`+`@guard(Risk.ACTIVE)`+persist; `rules.py` detección determinista; `payloads.py`. Es el espejo a calcar. |
| `{ref.http_probe}` | `src/nexus/tools/http_probe/core.py` — uso de httpx testeable con `MockTransport` vía parámetro `client=`. |
| `{model.finding}` | `nexus.models.finding.Finding` — dataclass con `tool, category, severity(Literal critical/high/medium/low/info), title, description, target, id, cvss, evidence, owasp_ref(list[str]), remediation, timestamp, raw_output(dict)`; `__post_init__` normaliza `target`; `to_dict()` omite `raw_output`. |
| `{finding.severity_levels}` | `['critical','high','medium','low','info']`. |
| `{model.snapshot}` | `ResponseSnapshot(status:int, length:int, elapsed_seconds:float, body:str)` — captura mínima de respuesta que `core.py` fabrica para que `rules.py` sea testeable sin httpx. Cada tool define el suyo en su `rules.py` (mirror de `{ref.sqli_probe}`). |
| `{decorator.guard_active}` | `@guard(risk=Risk.ACTIVE)` — `from nexus.safety import Risk, guard`. Va DEBAJO de `@tool`. `Risk.ACTIVE` = probe de detección no-destructiva, autónoma (sin HITL). |
| `{decorator.guard_exploit}` | `@guard(risk=Risk.EXPLOIT)` — `Risk.EXPLOIT` = acción intrusiva/state-changing; `decide_hitl_required` devuelve True → el gateway invoca `hitl.confirm`. |
| `{risk.active}` | `Risk.ACTIVE` (IntEnum=2): autónoma, sin prompt. |
| `{risk.exploit}` | `Risk.EXPLOIT` (IntEnum=3): HITL obligatorio por acción. |
| `{gateway.enforce}` | `nexus.safety.gateway.enforce(...)` — pipeline kill-switch→scope→policy/HITL→audit; cualquier deny → `GuardError` → el decorador devuelve JSON `{"target","count":0,"findings":[],"blocked":"blocked by policy: <reason>"}`. NO se modifica en este slice. |
| `{gateway.confirm}` | `nexus.safety.hitl.confirm(*, tool, target, risk)` — prompt CLI; **no-tty → deny**; `y/yes` → True. |
| `{lab.allowlist}` | Targets del lab Docker bind-only `127.0.0.1` (Juice Shop / DVWA / WebGoat / DVNA). El gateway valida scope vía `CONFIG.scope_allowlist`; las tools NO reimplementan allowlist propia (el `@guard` la aplica). |
| `{owasp.a03}` | `["A03:2021"]` — Injection (cubre tanto XSS reflejado como command injection en OWASP Top 10 2021). |
| `{tool.timeout}` | `DEFAULT_TIMEOUT = 30.0` segundos en `core.probe` (mirror de `{ref.sqli_probe}`), explícito en httpx; debe ser `> time_threshold + margen`. |
| `{cmdi.defaults}` | `time_threshold=4.0`, `sleep_duration=5` (mirror de `{ref.sqli_probe}` time-based): el delay inyectado (5s) supera el umbral (4s) con margen, y el baseline rápido (<1s) permite distinguir. |
| `{redline.lab}` | Líneas rojas pentest no negociables: solo lab Docker `127.0.0.1`, datos mock, HITL para exploits intrusivos. El gateway las hace cumplir; el diseño no las puede contradecir. |
| `{xss.severity}` | Tabla de severidad determinista de `xss_probe` por contexto de reflexión — definida en Interfaces / Data Contracts (sección `xss_probe`). |
| `{cmdi.severity}` | Severidad determinista de `command_injection` (`critical` en RCE confirmada) — definida en Interfaces / Data Contracts (sección `command_injection`). |
| `{decision.d001}`..`{decision.d006}` | Alias de las decisiones bloqueadas `D-001`..`D-006` de la sección Decisions (referenciables por token). |

Restricciones del stack: Python + httpx síncrono (`httpx.Client`); SQLite de findings (`findings.db`) vía `make_engine`/`save_many`; agentes LLM locales (`qwen3:8b`) que ven la firma `@tool`; ruff + mypy en `pyproject.toml`. Las decisiones bloqueadas del gateway viven en `docs/design/2026-06-22-safety-policy-gateway.md` y en `plans/DECISIONS.md` (ADR-001..004); este diseño las respeta, no las renombra ni redefine.

## Decisions

- **D-001** (locked): `xss_probe` se decora `@tool(approval_mode="never_require")` + `{decorator.guard_active}`. Detecta **XSS reflejado**: fuzzea cada query param + cada campo string top-level del body JSON, uno a la vez (mirror `{ref.sqli_probe}`). Inyecta un **marcador único** (token aleatorio por ejecución) en **tres contextos de reflexión** — raw-HTML, atributo, script — usando payloads probe diseñados para cada contexto. Emite Finding cuando el marcador se refleja **sin escapar** en el body de respuesta. Severidad por contexto vía `{xss.severity}`; `owasp_ref` `{owasp.a03}`. — porque la reflexión sin escapar de un marcador controlado es la señal canónica y de bajo falso-positivo de XSS reflejado, y reusar la mecánica fuzz-por-parámetro de `{ref.sqli_probe}` minimiza superficie nueva. `Risk.ACTIVE` porque inyectar y observar reflexión NO altera estado del target (autónoma, sin HITL).

- **D-002** (locked): `command_injection` se decora `@tool(approval_mode="always_require")` + `{decorator.guard_exploit}`. Prueba RCE con **marcador BENIGNO**: (a) **in-band** — inyecta separadores de comando (`;`, `|`, `&`, `&&`, `$(...)`, backticks) + `echo <unique-token>` y detecta el token en la respuesta; (b) **blind** — inyecta `sleep <N>` y detecta el delay (umbral tipo time-based de `{ref.sqli_probe}`, ver `{cmdi.defaults}`). Severidad `critical` en RCE confirmada; `owasp_ref` `{owasp.a03}`. — porque ejecutar un comando en el target (aunque benigno) es state-changing/intrusivo: `Risk.EXPLOIT` fuerza que **cada intento** pase por `{gateway.confirm}`, validando el camino EXPLOIT→HITL del gateway end-to-end. El `approval_mode="always_require"` del `@tool` y el `@guard(Risk.EXPLOIT)` son consistentes (doble cinturón: Agent Framework + gateway interno).

- **D-003** (locked): `command_injection` **NO** ejecuta comandos arbitrarios del atacante — solo marcadores `echo`/`sleep` (proof-of-exploit responsable). — porque el objetivo es **probar** la RCE sin causar daño ni convertir la tool en un arma; un `echo`/`sleep` demuestra ejecución de comandos sin tocar ficheros, procesos ni datos. La extensión "comando opcional tras aprobación" se reconoce como futura pero queda **fuera de scope** (ver Non-Goals). Esta decisión es una concreción de `{redline.lab}`.

- **D-004** (locked): ambas tools siguen `{pattern.tool}`: `src/nexus/tools/<tool>/{__init__.py, core.py, tool.py, rules.py}` (+ `payloads.py`) + `tests/test_<tool>.py`. Salida normalizada a `{model.finding}` y persistida best-effort vía `from nexus.storage import make_engine, save_many`. `tool.py` devuelve la misma forma JSON-string que `{ref.sqli_probe}` (`target/method/count/by_severity/findings` + `error`/`persist_error`). — porque la uniformidad del patrón hace que el ReportAgent, la DB y los tests traten todas las tools igual, y que `core.py`/`rules.py` sean lógica pura testeable en aislamiento.

- **D-005** (locked): wiring mínimo — registrar `xss_probe` y `command_injection` en la lista `tools=[...]` de `build_web_agent` en `src/nexus/agents/web.py`, junto a `sqli_probe`. Solo cambia la lista de tools (y, opcionalmente, una línea de INSTRUCTIONS describiéndolas). — porque el WebAgent es el especialista web ya existente; no hace falta un agente nuevo (Non-Goal), y mantener el cambio acotado reduce el riesgo de regresión en el routing/handoff.

- **D-006** (locked): los tests mockean la red (`httpx.MockTransport` vía el parámetro `client=` de `core.probe`, como `{ref.sqli_probe}`/`{ref.http_probe}`). Los tests de payload de la tool **neutralizan el gateway** con una fixture autouse: `monkeypatch.setattr(nexus.safety.gateway, "enforce", lambda **k: None)` — porque el gateway tiene sus propios tests y aquí queremos probar la lógica de la tool, no re-testear el enforcement. **ADEMÁS** un test del camino HITL real para `command_injection`: contra un target en `{lab.allowlist}`, sin tty → `confirm` deniega → la tool devuelve el JSON `blocked`; con `confirm` monkeypatcheado a `True` → procede. — porque ese test es la validación end-to-end de que `Risk.EXPLOIT` enruta por HITL, que es media razón de ser de este slice.

## Interfaces / Data Contracts

### `xss_probe`

`core.probe` (lógica pura, nunca lanza — mirror de `{ref.sqli_probe}`):

```python
def probe(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    timeout: float = DEFAULT_TIMEOUT,        # {tool.timeout}
    client: httpx.Client | None = None,      # inyectable para MockTransport
) -> list[Finding]:
    ...
```

`@tool` wrapper (lo que ve el LLM; firma traducida — `body_json` es STRING):

```python
@tool(approval_mode="never_require")
@guard(risk=Risk.ACTIVE)                     # {decorator.guard_active}
def xss_probe(
    url: str,
    method: str = "GET",
    body_json: str | None = None,
) -> str:
    ...
```

Mecánica: por cada punto de inyección (query param o campo string top-level del body), envía un payload por cada contexto de reflexión con un marcador único (token aleatorio por ejecución); `rules.py` decide reflexión y contexto sobre el `{model.snapshot}`.

`{xss.severity}` — reglas de severidad deterministas (en `rules.py`):

| Condición de reflexión del marcador | Severidad | Razón |
|---|---|---|
| Reflejado UNESCAPED en contexto raw-HTML (`<...marcador...>` ejecutable) | `high` | XSS reflejado explotable directo. |
| Reflejado rompiendo contexto de atributo (comilla/`>` no escapados) | `high` | Permite breakout a HTML/JS ejecutable. |
| Reflejado rompiendo contexto de script (comilla/`</script>` no escapados) | `high` | Inyección directa en JS. |
| Reflejado pero **escapado/encoded** (`&lt;`, `&quot;`, entity) | `info` | Reflejo presente pero neutralizado: señal informativa, no vuln. |
| No reflejado | (sin Finding) | — |

Campos del `{model.finding}` que `xss_probe` setea: `tool="xss_probe"`, `category="web"`, `severity` por `{xss.severity}`, `title`/`description` (parámetro + contexto), `target=url`, `evidence` (payload + contexto + snippet del body donde apareció el marcador), `owasp_ref={owasp.a03}`, `remediation` (output encoding contextual + CSP), `raw_output={"context":..., "param":..., "location": "query|body", "payload":..., "marker":..., "escaped": bool}`.

### `command_injection`

`core.probe` (lógica pura, nunca lanza):

```python
def probe(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    time_threshold: float = 4.0,             # {cmdi.defaults}
    sleep_duration: int = 5,                 # {cmdi.defaults}
    timeout: float = DEFAULT_TIMEOUT,        # {tool.timeout}; > time_threshold + margen
    client: httpx.Client | None = None,
) -> list[Finding]:
    ...
```

`@tool` wrapper:

```python
@tool(approval_mode="always_require")
@guard(risk=Risk.EXPLOIT)                    # {decorator.guard_exploit}
def command_injection(
    url: str,
    method: str = "GET",
    body_json: str | None = None,
    time_threshold: float = 4.0,             # {cmdi.defaults}
    sleep_duration: int = 5,                 # {cmdi.defaults}
) -> str:
    ...
```

Mecánica por punto de inyección: (a) **in-band** — para cada separador (`;`, `|`, `&`, `&&`, `$(...)`, backticks), construye `<sep> echo <unique-token>` y `rules.py` busca el `<unique-token>` en el body; (b) **blind** — solo si el baseline es rápido (`< 1.0s`), inyecta `<sep> sleep <sleep_duration>` y `rules.py` aplica el umbral time-based (`elapsed >= time_threshold` con baseline `< 1s`), mirror de `detect_time_based` de `{ref.sqli_probe}`.

`{cmdi.severity}` — severidad: `critical` cuando se confirma RCE in-band (token reflejado en respuesta) o blind (delay sobre umbral). No hay variante de menor severidad: la ejecución de comandos es siempre crítica.

Campos del `{model.finding}` que `command_injection` setea: `tool="command_injection"`, `category="web"`, `severity="critical"`, `title`/`description` (parámetro + técnica in-band/blind), `target=url`, `evidence` (payload + token o (baseline_elapsed, timed_elapsed, threshold)), `owasp_ref={owasp.a03}`, `remediation` (evitar shell, usar APIs sin shell / allow-list de args), `raw_output={"technique":"in-band|blind","param":...,"location":...,"payload":...,"marker_or_delay":...}`.

### Contrato de retorno de `tool.py` (ambas, idéntico a `{ref.sqli_probe}`)

```json
{
  "target": "...", "method": "...", "count": N,
  "by_severity": {...}, "findings": [ /* Finding.to_dict() */ ],
  "persist_error": "...",   // solo si save_many falló
  "error": "..."            // solo si probe() lanzó (no debería) o body_json inválido
}
```

En deny del gateway, el `@guard` intercepta y devuelve (sin llegar a `core.probe`):
`{"target": "...", "count": 0, "findings": [], "blocked": "blocked by policy: <reason>"}` — forma fijada por `{gateway.enforce}`.

## Do's and Don'ts

- DO: pon `{decorator.guard_active}` / `{decorator.guard_exploit}` **debajo** de `@tool` — porque el gateway debe envolver la función que el agente invoca, y `@guard` lee el primer arg (`url`/`target`) para resolver scope; el orden es el patrón verificado en `{ref.sqli_probe}`.
- DO: deja que el `@guard` aplique scope/allowlist; NO reimplementes una allowlist local en `tool.py` — porque `{gateway.enforce}` es la única fuente de verdad de scope (kill-switch + `CONFIG.scope_allowlist`), y duplicarla crea divergencia silenciosa.
- DO: usa un **marcador único por ejecución** (token aleatorio) en xss_probe y en el `echo` de command_injection — porque un token único elimina falsos positivos por contenido preexistente del body y hace la evidencia inequívoca.
- DO: pasa `httpx timeout={tool.timeout}` explícito y `> time_threshold + margen` en command_injection — porque un `sleep` largo no debe gatillar timeout natural y confundirse con error de red.
- DO: en blind RCE, exige baseline rápido (`< 1.0s`) antes de medir delay — porque un target lento de por sí no permite distinguir `sleep` de latencia normal (mirror `detect_time_based`).
- DO: devuelve Finding de error gracioso desde `core.py` ante cualquier excepción — porque el ciclo del agente no debe caerse si una tool falla (contrato `{pattern.tool}`).
- DON'T: NO ejecutes comandos arbitrarios en command_injection — solo `echo`/`sleep` (`{decision.d003}`) — porque pentest-safety/`{redline.lab}` prohíbe acciones destructivas y el objetivo es probar, no explotar.
- DON'T: NO bajes `command_injection` a `Risk.ACTIVE` para evitar el prompt — porque ejecuta un comando (state-changing) y `{risk.exploit}`+HITL es no negociable (`{decision.d002}`, `{redline.lab}`).
- DON'T: NO pongas lógica de severidad en `core.py` — vive en `rules.py` (`{xss.severity}`/`{cmdi.severity}`) para testearla aislada — porque el patrón exige `rules.py` puro (dicts+regex, sin IO).
- DON'T: NO consultes el LLM ni la DB desde `core.py`/`rules.py` — porque son capas de lógica pura; la persistencia vive solo en `tool.py` (best-effort).
- DON'T: NO modifiques `src/nexus/safety/` ni el schema de findings — porque están fuera del scope de este slice (Non-Goals) y tienen sus propios diseños/tests.

## Risks

- **Falsos positivos en detección de reflexión (XSS)**: una app puede reflejar el marcador escapado o dentro de un comentario/CDATA no ejecutable. Mitigación: distinguir explícitamente reflexión UNESCAPED vs escaped (`{xss.severity}` baja a `info` si escapado); marcador único para evitar coincidencias accidentales; payloads por contexto que sólo "rompen" si realmente se interpola sin sanitizar.
- **Falsos positivos por timing en blind RCE**: un pico de latencia puede simular un `sleep`. Mitigación: baseline rápido obligatorio (`< 1s`) + umbral con margen (`{cmdi.defaults}`); se acepta el límite single-shot de `{ref.sqli_probe}` (lab determinista, no producción); documentado en Known Gaps.
- **Encoding de payloads**: separadores de comando y marcadores pueden alterarse por URL-encoding / framework. Mitigación: construir la request con `urlencode` como `{ref.sqli_probe}` (deja que httpx encode consistentemente); incluir variantes de separador; la detección busca el token/delta tras posible decode del servidor.
- **HITL bloquea en entornos no-tty (CI/agente headless)**: `{gateway.confirm}` deniega sin tty, así que `command_injection` siempre devolverá `blocked` cuando corre el agente sin terminal interactiva. Mitigación: es el comportamiento correcto y deseado (fail-safe); el test HITL de `{decision.d006}` lo cubre en ambos sentidos (deny no-tty / proceed con confirm=True).
- **Coste de requests (O(params × payloads × contextos))**: más contextos/separadores multiplican requests. Mitigación: un Finding por (param, técnica) con `break` al primer match, mirror de `{ref.sqli_probe}`; targets son `{lab.allowlist}` locales (latencia baja).

## Iteration Guide

- Trabaja UNA tool a la vez: cierra `xss_probe` (core+rules+payloads+tool+tests, verde) antes de empezar `command_injection`. Cobertura parcial de dos tools es peor que una completa.
- Refiere componentes y valores por token directamente (`{tool.timeout}`, `{cmdi.defaults}`, `{xss.severity}`, `{decorator.guard_exploit}`).
- Calca la forma de `{ref.sqli_probe}`: `InjectionPoint`, `_extract_query_points`, `_extract_body_points`, `_build_request_args`, `_send`→`{model.snapshot}`, `_probe_point`. No reinventes la mecánica de fuzz-por-parámetro.
- Añade payloads/contextos nuevos como entradas separadas en `payloads.py`, no reescribas los existentes.
- El wiring del WebAgent (`{decision.d005}`) es el ÚLTIMO paso, tras tener ambas tools verdes; solo toca `tools=[...]` (+ opcional INSTRUCTIONS).
- Tras escribir cada tool, corre `python -m pytest tests/test_<tool>.py -v` y `ruff check` / `mypy` antes de pasar a la siguiente.
- Recuerda la frontera: este doc NO implementa; el código lo hace un implementador tras `plan-checker`.

## Known Gaps / Open Questions

- **Single-shot timing en blind RCE**: igual que `{ref.sqli_probe}`, no re-confirmamos el delay con un segundo intento. Suficiente para lab determinista; insuficiente para producción (que no es objetivo).
- **Solo body JSON top-level string**: bodies anidados, form-urlencoded y multipart no se fuzzean (consistente con `{ref.sqli_probe}`); posible v2.
- **Contextos de reflexión XSS limitados a tres** (raw-HTML, atributo, script): no cubre contextos URL/CSS/JSON-in-HTML ni eventos on*; ampliable como entradas nuevas en `payloads.py`.
- **Marcador `echo`/`sleep` asume shells POSIX-like**: el `sleep`/`echo` blind/in-band asume un intérprete tipo Unix; targets Windows-shell quedarían sin cubrir (los targets del lab son Linux Docker, así que es aceptable).
- **Texto exacto de INSTRUCTIONS del WebAgent**: el wording de la línea que describe las dos tools nuevas se deja a criterio del implementador (no normativo); solo la lista `tools=[...]` es contractual (`{decision.d005}`).
- **Inventario de separadores/contexto-payloads concretos**: las listas exactas en `payloads.py` (qué separadores, qué payload por contexto) son detalle de implementación dentro de las reglas de `{decision.d001}`/`{decision.d002}`; el diseño fija la mecánica y la semántica, no las cadenas literales.

## PLANNING COMPLETE
