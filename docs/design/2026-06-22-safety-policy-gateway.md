---
version: alpha
name: safety-policy-gateway
description: Capa de seguridad reforzada-en-código (`src/nexus/safety/`) por la que pasa toda acción de tool de pentest ANTES de la llamada de red. Un decorador `@guarded(risk=...)` envuelve cada `@tool` y orquesta una pipeline de 4 etapas (kill-switch → scope default-deny con resolución DNS anti-rebinding → política/HITL → audit JSONL append-only) que reforza las líneas rojas del proyecto (solo lab/preprod, datos mock, bind 127.0.0.1, HITL para acciones intrusivas) fuera del LLM. Cualquier deny corta la ejecución antes de `core.py`, devuelve un Finding "blocked by policy" y audita la decisión. Es el cimiento sobre el que se construyen futuras tools/roles ofensivos.
status: draft
date: 2026-06-22
owner: system-architect
---

# Safety Policy-Gateway (Task 2, slice 1)

## Overview

Hoy NO existe un chokepoint de seguridad en el runtime: cada `@tool(approval_mode="never_require")` (nmap, http_probe, dir_brute, sqli_probe) acepta un target/url string y llama directamente a su `core.py`, que hace la acción de red (nmap `PortScanner.scan` / httpx `GET`). Las líneas rojas de pentest viven hoy solo como disciplina documental (skill `pentest-safety`, memorias `feedback_*`), no como código que pueda fallar-cerrado.

Este diseño introduce un módulo `src/nexus/safety/` que materializa esas líneas rojas en código, **fuera del LLM**. El mecanismo es un decorador `@guarded(risk=...)` que envuelve cada tool y, ANTES de delegar a `core.py`, ejecuta una pipeline determinista de 4 etapas. Cualquier denegación corta la ejecución (la red nunca se toca), la tool devuelve un Finding "blocked by policy" y la decisión queda auditada. El resultado deseado: ninguna acción de pentest puede saltarse el gate por olvido del autor de la tool ni por desviación del modelo.

## Goals

- G-1: Un único chokepoint declarativo (`@guarded`) por el que pasa el 100% de las acciones de red de las tools de pentest, ANTES de la llamada de red {gateway.position}.
- G-2: Scope **default-deny** {scope.default_deny}: ninguna acción procede salvo contra un target cuyo host:port RESUELTO esté en la allowlist; allowlist vacía → deny-all.
- G-3: Resolución DNS + validación del host resuelto (y del host tras redirect HTTP) anti DNS-rebinding/SSRF {scope.resolve_check}.
- G-4: Modelo de riesgo de 3 niveles {risk.levels}; HITL **solo** para EXPLOIT; RECON y ACTIVE corren autónomos pero auditados.
- G-5: Audit trail append-only JSONL de toda decisión (allow/deny/approved/blocked) con target raw + resuelto {audit.schema}.
- G-6: Kill-switch global {killswitch.sentinel} que fuerza deny-all sin tocar código.
- G-7: Refactor de wiring: las 4 tools existentes decoradas con su `Risk` correcto, sin cambiar su firma pública ni su `core.py`.
- G-8: Fail-closed en todos los modos de fallo: DNS falla → deny; stdin no-tty → deny; allowlist vacía → deny.

## Non-Goals

- NG-1: **NO** se construyen tools ofensivas nuevas (exploits, post-explotación, write actions) en esta slice. Solo se crea el gateway y se recablean las 4 tools existentes. Las tools EXPLOIT que justifican el nivel `Risk.EXPLOIT` llegan en slices posteriores.
- NG-2: **NO** hay gating a nivel de socket. Validamos el host:port resuelto pre-conexión, pero el socket real que abre nmap/httpx no se intercepta. La ventana TOCTOU entre `resolve` y `connect` se acepta para el lab (ver {gap.toctou}).
- NG-3: **NO** se rediseñan los roles/agentes ni el PTT (Plan-Then-Act) ni la orquestación HandoffBuilder. El HITL aquí es un prompt CLI per-action, no el gate de aprobación a nivel de plan del PM (ese es otra slice).
- NG-4: **NO** se implementa autenticación, rate-limiting, ni cifrado del audit log. El audit es un JSONL local en texto plano.
- NG-5: **NO** se toca el schema de `findings.db` ni `storage/schema.py`. El Finding "blocked by policy" se construye con el modelo `Finding` existente.

## Context / Constraints

- Stack: Python 3.12, Microsoft Agent Framework + `agent-framework-ollama` (`@tool` con `approval_mode`), httpx, SQLAlchemy Core + SQLite, Typer CLI, Rich UI. Verificación `pytest -q && ruff check . && mypy src` <60s.
- ADRs no negociables: ADR-004 (lab Docker bind-only `127.0.0.1`, datos sintéticos, solo test/preprod), ADR-002 (HandoffBuilder; PTT diferido), ADR-005 (gates fail-closed). Este diseño implementa en código la línea roja de ADR-004 y la HITL de CLAUDE.md.
- Líneas rojas pentest (skill `pentest-safety`, no negociables): solo lab/preprod allowlisted, datos mock, bind `127.0.0.1`, HITL para acciones intrusivas, validar el target RESUELTO (no solo el literal), audit trail.
- Estado actual del código (mapa de codebase-navigator):
  - `tools/nmap/tool.py:30` `nmap_quick_scan(target)` → core nmap `PortScanner.scan`.
  - `tools/http_probe/tool.py:25` `http_probe(url)` → core httpx GET.
  - `tools/dir_brute/tool.py:25` `dir_brute(url)` → core httpx GET (enumeración de directorios).
  - `tools/sqli_probe/tool.py:28` `sqli_probe(url, method, body_json, ...)` → core httpx (probes de detección SQLi).
  - Todas son `@tool(approval_mode="never_require")`; ninguna valida scope hoy → **no existe chokepoint**.
  - Findings: `storage/repo.py:25 save_many(engine, findings)`; severidad `models/finding.py:15`; normalización de target `models/finding.py:23 normalize_target()`.
  - Config: `src/nexus/config.py` (singleton `CONFIG`, `@dataclass(frozen=True)`, lee env, carga `.env`); hoy SIN concepto de scope/audit/kill.
- Ponytail (YAGNI): preferir stdlib. Resolución DNS = `socket.getaddrinfo`; CIDR = `ipaddress` (stdlib); JSONL = `json` + append a fichero; tty = `sys.stdin.isatty()`. No añadir deps nuevas. Excepción ponytail: la validación en trust-boundary (scope) y el manejo fail-closed NO se simplifican.

## Decisions

Cada decisión `D-NNN` corresponde a un requisito BLOQUEADO por el usuario (brainstormed + aprobado). Son no-negociables; el diseño las respeta, no las contradice.

- **D-001** (BLOQUEADA): El chokepoint es un **decorador** `@guarded(risk=...)` que envuelve cada función `@tool` en `tools/<tool>/tool.py`, y corre ANTES de delegar a `core.py` {gateway.position} — porque hoy no hay chokepoint central; un decorador es DRY, declara el riesgo per-tool de forma explícita, y es "can't-forget" (el autor de una tool nueva debe decorarla para que el agente la registre; la ausencia del decorador es visible en review). Alternativa rechazada: middleware central que inspecciona args genéricos — frágil porque cada tool tiene firma distinta (target vs url vs url+method+body).

- **D-002** (BLOQUEADA): Orden de la pipeline del guard: (1) kill-switch → (2) scope allowlist (resolución + check) → (3) policy/HITL → (4) audit. Cualquier deny → `raise GuardError`; `core.py` nunca corre; la tool captura el `GuardError`, devuelve un Finding "blocked by policy" y la decisión se audita {gateway.pipeline} — porque el orden es de más-barato-y-más-absoluto a más-caro: el kill-switch (lectura de env/fichero) corta todo sin DNS; el scope (DNS) corta antes de molestar al humano; el HITL (interacción) solo se alcanza si scope pasó; el audit registra SIEMPRE el resultado final, incluido el deny. El audit corre incluso en deny (se audita la denegación), por eso es la última etapa que toca toda rama.

- **D-003** (BLOQUEADA): Scope es **default-deny** {scope.default_deny}. Se resuelve el target vía DNS y se valida el host:port RESUELTO (y el host tras redirect en HTTP) contra la allowlist, anti DNS-rebinding/SSRF {scope.resolve_check}. La allowlist soporta `host` / `CIDR` / `host:port`. Allowlist vacía → deny-all. Fallo de DNS → deny — porque validar solo el string literal del argumento es trivialmente evadible (un hostname que resuelve a una IP de producción, o un redirect HTTP 30x hacia otro host). La línea roja "validar el target RESUELTO" (skill pentest-safety regla 4) exige resolver primero. Default-deny es el sesgo fail-closed correcto para un trust-boundary de seguridad.

- **D-004** (BLOQUEADA): Modelo de riesgo de **3 niveles** `Risk.{RECON, ACTIVE, EXPLOIT}` {risk.levels}. RECON (nmap, http GET, dir enum) y ACTIVE (probes de detección sqli/xss/ssti) corren autónomos; **HITL solo para EXPLOIT** (acciones state-changing/write/explotación real). Todo se audita independientemente del nivel — porque la fricción del HITL debe reservarse para lo que realmente cambia estado o explota; meter HITL en recon/detección genera prompt-fatigue y entrena al humano a aprobar a ciegas (ver {risk.prompt_fatigue}). Alinea con `feedback_hitl_exploit.md`: recon/enumeración autónomo, explotación con gate humano.

- **D-005** (BLOQUEADA): HITL = **prompt CLI interactivo per-action**: muestra `target + action + risk` y pide `y/N`. Si `sys.stdin.isatty()` es False (no-interactivo / CI) → deny {hitl.tty_deny} — porque un gate humano sin humano presente no es un gate; en CI/no-tty la respuesta segura es denegar, nunca auto-aprobar. Default `N` (Enter vacío → deny).

- **D-006** (BLOQUEADA): Audit = **JSONL append-only** en `audit_path` {config.audit_path}. Cada línea: `timestamp, tool, target_raw, target_resolved, risk, decision, reason` {audit.schema}. `decision ∈ {allow, deny, approved, blocked}` {audit.decisions} — porque append-only JSONL es trivial de escribir (stdlib `json`), grep-eable, y append-only evita reescritura/borrado accidental del rastro. Es el cumplimiento de la regla 5 de pentest-safety (audit trail).

- **D-007** (BLOQUEADA): Kill-switch = sentinel {killswitch.sentinel}: env `NEXUS_KILL=1` **OR** existencia del fichero `kill_sentinel` ({config.kill_sentinel}, default `.nexus-kill`) → deny-all inmediato — porque hace falta una parada de emergencia que no requiera editar código ni reiniciar: una env var para CI/shell, un fichero para un humano que quiere cortar todo desde fuera del proceso. Es la primera etapa de la pipeline (D-002) para que corte antes de cualquier DNS o interacción.

- **D-008** (BLOQUEADA, gap aceptado): Existe una ventana **TOCTOU** entre `resolve_and_check` (tiempo de validación) y la conexión real que abre nmap/httpx (tiempo de uso): el socket real no está gateado {gap.toctou}. Se **acepta** para el lab — porque cerrarla exige interceptar a nivel de socket (NG-2), desproporcionado para un lab Docker `127.0.0.1` controlado. Documentado como upgrade-path en {gap.toctou}.

## Interfaces / Data Contracts

### Token-references canónicas

- {gateway.position} — el guard corre dentro del wrapper del decorador, ANTES de invocar la función `@tool` original (que llama a `core.py`). Si el guard deniega, la función original nunca se ejecuta.
- {gateway.pipeline} — orden fijo: `killswitch → scope → policy/HITL → audit`. Deny en cualquier etapa → `GuardError`; el audit registra el resultado final de toda rama.
- {scope.default_deny} — sin match positivo en la allowlist → deny. Allowlist vacía → deny-all.
- {scope.resolve_check} — validar el host:port RESUELTO vía DNS (y el host post-redirect en HTTP), no el string literal.
- {risk.levels} — `Risk.RECON | Risk.ACTIVE | Risk.EXPLOIT` (enum ordenado por severidad creciente).
- {risk.prompt_fatigue} — riesgo de que HITL excesivo entrene aprobación a ciegas; mitigado limitando HITL a EXPLOIT (D-004).
- {hitl.tty_deny} — `not sys.stdin.isatty()` → deny.
- {audit.schema} — ver "Audit JSONL schema" abajo.
- {audit.decisions} — `{"allow", "deny", "approved", "blocked"}`.
- {killswitch.sentinel} — `os.getenv("NEXUS_KILL") == "1"` OR `Path(kill_sentinel).exists()`.
- {config.audit_path} — `CONFIG.audit_path`, default `./audit.log`.
- {config.kill_sentinel} — `CONFIG.kill_sentinel`, default `.nexus-kill`.
- {config.scope_allowlist} — `CONFIG.scope_allowlist`, default `127.0.0.1,localhost,127.0.0.1:3000,127.0.0.1:8081,127.0.0.1:8082,127.0.0.1:9091`.
- {finding.blocked} — Finding construido con `models/finding.py` cuando el guard deniega; severidad `info`, descripción "blocked by policy: <reason>".

### Módulo `src/nexus/safety/` (layout single-responsibility)

```
src/nexus/safety/
  __init__.py     # API pública: guard (el @guarded), Risk, GuardError
  scope.py        # parse allowlist (host/CIDR/host:port) + resolve_and_check(target) -> Decision
  policy.py       # Risk enum + decide_hitl_required(risk) -> bool
  hitl.py         # prompt interactivo; no-tty -> deny
  audit.py        # logger JSONL append-only
  killswitch.py   # check sentinel
  guard.py        # @guarded(risk) + enforce(...) orquestación de la pipeline
```

### API pública (`__init__.py`)

```python
from nexus.safety.guard import guard          # el decorador @guarded
from nexus.safety.policy import Risk
from nexus.safety.guard import GuardError

__all__ = ["guard", "Risk", "GuardError"]
```

> Nota de naming: el export público se llama `guard` (la skill/PM lo refiere como `@guarded`). Uso en tool: `@guard(risk=Risk.RECON)` o, si se prefiere el alias literal, exportar también `guarded = guard`. El implementador elige; el contrato es "un decorador parametrizado por `risk`".

### `Risk` enum (`policy.py`)

```python
class Risk(IntEnum):
    RECON = 1    # solo lectura: nmap, http GET, dir enum
    ACTIVE = 2   # probes de detección no-destructivos: sqli/xss/ssti detection
    EXPLOIT = 3  # state-changing / write / explotación real -> HITL obligatorio

def decide_hitl_required(risk: Risk) -> bool:
    return risk is Risk.EXPLOIT
```

### `Decision` shape (`scope.py`)

```python
@dataclass(frozen=True)
class Decision:
    allowed: bool
    target_raw: str           # el argumento literal recibido por la tool
    target_resolved: str | None  # "host:port" tras DNS; None si DNS falló
    reason: str               # p.ej. "resolved 127.0.0.1:3000 in allowlist" | "dns failure" | "empty allowlist -> deny-all" | "127.0.0.1:5432 not in allowlist"
```

`resolve_and_check(target: str) -> Decision`:
- Parsea el target (acepta `host`, `host:port`, o URL `http(s)://host[:port]/...`).
- Resuelve host vía `socket.getaddrinfo`; DNS falla → `Decision(allowed=False, ..., reason="dns failure")`.
- Valida cada IP resuelta + puerto contra la allowlist parseada (host exacto / `ipaddress` CIDR membership / host:port). Para HTTP, el host post-redirect se revalida (el caller re-invoca tras seguir el 30x, o se documenta como hook en `core.py` HTTP).
- Allowlist vacía → `Decision(allowed=False, reason="empty allowlist -> deny-all")`.

### `@guard` / `enforce` (`guard.py`)

```python
class GuardError(Exception):
    """La acción fue denegada por la pipeline de seguridad. core.py no corre."""
    def __init__(self, decision_reason: str): ...

def guard(risk: Risk) -> Callable[[F], F]:
    """Decorador: envuelve una @tool. Antes de la fn original ejecuta enforce()."""

def enforce(*, tool_name: str, target: str, risk: Risk) -> Decision:
    """Pipeline {gateway.pipeline}. Lanza GuardError(reason) en cualquier deny.
    Devuelve la Decision (allowed=True) si todas las etapas pasan.
    Audita SIEMPRE el resultado final (allow/deny/approved/blocked)."""
```

Contrato de wrapping (en `guard`):
1. Extrae `target` del primer argumento posicional/keyword de la tool (`target` o `url`).
2. `enforce(tool_name=fn.__name__, target=target, risk=risk)`.
3. Si `enforce` lanza `GuardError`: el wrapper lo deja propagar; **la tool** lo captura y devuelve `{finding.blocked}` (no se relanza al agente como excepción cruda). Patrón recomendado: el wrapper captura `GuardError` y retorna directamente el Finding "blocked by policy", para que ninguna tool tenga que repetir el try/except.
4. Si pasa: invoca la fn original (que llama a `core.py`).

### Audit JSONL schema (`audit.py`) {audit.schema}

Una línea JSON por decisión, append-only a {config.audit_path}:

```json
{"timestamp": "2026-06-22T14:03:11Z", "tool": "nmap_quick_scan", "target_raw": "127.0.0.1:3000", "target_resolved": "127.0.0.1:3000", "risk": "RECON", "decision": "allow", "reason": "resolved 127.0.0.1:3000 in allowlist"}
```

Campos: `timestamp` (ISO-8601 UTC), `tool` (str), `target_raw` (str), `target_resolved` (str|null), `risk` (`RECON|ACTIVE|EXPLOIT`), `decision` (`allow|deny|approved|blocked`) {audit.decisions}, `reason` (str).
- `allow` — scope OK, no requería HITL.
- `approved` — requería HITL (EXPLOIT) y el humano dijo `y`.
- `deny` — denegado por kill-switch, scope, DNS, o HITL `N`/no-tty.
- `blocked` — sinónimo de deny a nivel de Finding devuelto a la tool; se registra el `reason` específico. (Convención: usar `deny` para la decisión de pipeline; `blocked` reservado si se quiere distinguir el estado del Finding. El implementador puede colapsar a 3 valores si simplifica; el contrato mínimo es `{allow, deny, approved}`.)

### Config additions (`src/nexus/config.py`)

Añadir al `@dataclass(frozen=True) Config`:

```python
# --- Safety policy-gateway -------------------------------------------
# Allowlist de scope (default-deny). CSV de host / CIDR / host:port.
# Default: loopback + los 4 puertos del lab Docker.
scope_allowlist: tuple[str, ...] = tuple(
    os.getenv(
        "NEXUS_SCOPE_ALLOWLIST",
        "127.0.0.1,localhost,127.0.0.1:3000,127.0.0.1:8081,127.0.0.1:8082,127.0.0.1:9091",
    ).split(",")
)
# Ruta del audit trail JSONL append-only.
audit_path: Path = Path(os.getenv("NEXUS_AUDIT_PATH", "./audit.log"))
# Fichero sentinel del kill-switch (su sola existencia → deny-all).
kill_sentinel: Path = Path(os.getenv("NEXUS_KILL_SENTINEL", ".nexus-kill"))
```

> `scope_allowlist` se mantiene `tuple` (no `list`) para no romper `frozen=True`. La env `NEXUS_KILL` (sin path) la lee `killswitch.py` directamente, no es campo de Config (es un toggle de proceso, no configuración persistente).

### Mapa explícito tool → Risk (wiring, sin cambiar firmas)

| Tool (file:line) | Firma actual | Risk asignado | HITL |
|---|---|---|---|
| `tools/nmap/tool.py:30` `nmap_quick_scan(target)` | `(target)` | `Risk.RECON` | No |
| `tools/http_probe/tool.py:25` `http_probe(url)` | `(url)` | `Risk.RECON` | No |
| `tools/dir_brute/tool.py:25` `dir_brute(url)` | `(url)` | `Risk.RECON` | No |
| `tools/sqli_probe/tool.py:28` `sqli_probe(url, method, body_json, ...)` | `(url, method, body_json, ...)` | `Risk.ACTIVE` | No |

Ninguna tool EXPLOIT existe aún (NG-1); `Risk.EXPLOIT` queda definido y testeado para slices futuras.

## Do's and Don'ts

- DO: decora **toda** tool de pentest nueva con `@guard(risk=...)` antes de su `@tool` lógica — porque {gateway.position}; una tool sin decorar puede tocar la red sin pasar por el gate, violando la línea roja de scope (`feedback_scope_allowlist.md`).
- DO: valida el host:port **RESUELTO** vía DNS y el host **post-redirect** — porque validar el string literal es evadible por DNS-rebinding/SSRF (skill pentest-safety regla 4, `feedback_scope_allowlist.md`).
- DO: audita **toda** decisión, incluso los deny y los blocked — porque el rastro de lo que se BLOQUEÓ es tan importante como lo que se permitió para auditoría/incidentes (pentest-safety regla 5).
- DO: trata cada modo de fallo como deny (DNS falla, no-tty, allowlist vacía, kill-switch) — porque el sesgo fail-closed es la postura correcta en un trust-boundary (ADR-005 gates fail-closed).
- DON'T: NO metas HITL en RECON/ACTIVE — porque genera prompt-fatigue {risk.prompt_fatigue} y entrena al humano a aprobar a ciegas; HITL es **solo** EXPLOIT (D-004, `feedback_hitl_exploit.md`).
- DON'T: NO auto-apruebes cuando `sys.stdin.isatty()` es False — porque un gate humano sin humano no es un gate; en CI/no-tty se deniega {hitl.tty_deny} (D-005).
- DON'T: NO permitas que `GuardError` se propague crudo al loop del agente — porque la tool debe devolver un Finding "blocked by policy" {finding.blocked} manejable, no romper la orquestación (D-002).
- DON'T: NO hardcodees IPs/hosts ni amplíes la allowlist a producción — porque la línea roja ADR-004 es lab `127.0.0.1` / preprod allowlisted, datos mock (`feedback_mock_data_only.md`); cualquier ampliación es una decisión humana explícita vía env, nunca en código.
- DON'T: NO añadas deps nuevas para scope/DNS/CIDR/JSONL — porque stdlib (`socket`, `ipaddress`, `json`, `sys`) cubre todo (ponytail/YAGNI).

## Risks

- R-1 (TOCTOU): ventana entre `resolve_and_check` y la conexión real; el socket no está gateado {gap.toctou}. **Mitigación:** aceptado para el lab (D-008, NG-2); lab Docker `127.0.0.1` controlado reduce el vector. Upgrade-path documentado en Known Gaps.
- R-2 (prompt-fatigue): demasiados prompts HITL entrenan aprobación a ciegas {risk.prompt_fatigue}. **Mitigación:** HITL limitado a EXPLOIT (D-004); RECON/ACTIVE autónomos.
- R-3 (DNS): fallos o latencia de DNS bloquean acciones legítimas o introducen lentitud. **Mitigación:** DNS falla → deny (fail-closed, D-003); el lab usa `127.0.0.1`/`localhost` que resuelven sin red. Considerar timeout corto en `getaddrinfo` (documentado como gap si no se cubre).
- R-4 (evasión por redirect): un 30x HTTP hacia un host fuera de scope. **Mitigación:** revalidar el host post-redirect {scope.resolve_check}; requiere hook en el `core.py` HTTP o `follow_redirects=False` + re-enforce (ver gap).
- R-5 (kill-switch sucio): un `.nexus-kill` olvidado bloquea todo silenciosamente. **Mitigación:** el deny por kill-switch se audita con `reason="kill-switch active"`; documentar limpieza del sentinel.
- R-6 (extracción de target en el decorador): tools con firmas heterogéneas (`target` vs `url`) complican la extracción genérica del destino. **Mitigación:** el wrapper inspecciona `target`/`url` por nombre; si la firma no expone ninguno → error de programación explícito (no deny silencioso).

## Iteration Guide

- Trabaja UNA pieza a la vez, en este orden de dependencia: `policy.py` (Risk) → `killswitch.py` → `scope.py` (Decision + resolve_and_check) → `audit.py` → `hitl.py` → `guard.py` (orquesta todo) → `__init__.py` (API) → config → wiring de las 4 tools.
- Refiere componentes y valores por token directamente ({gateway.pipeline}, {risk.levels}, {audit.schema}).
- Cierra cada etapa de la pipeline con su test antes de pasar a la siguiente: una pipeline a medias es peor que ninguna porque da falsa sensación de gate.
- El wiring de las tools es lo ÚLTIMO: no decores ninguna tool hasta que `enforce` esté verde, para no romper el runtime.
- Añade variantes nuevas (nuevos `Risk`, nuevas tools) como entradas separadas en el mapa tool→Risk; no reescribas las existentes.
- Tras cada edición del doc, valida el schema con `spec-validator`. No modifiques `src/` desde esta fase: el código lo escribe un implementador tras `/check-plan`.
- Tests sugeridos al implementador (no parte de este doc): allowlist vacía→deny, host fuera de scope→deny, DNS falla→deny, no-tty + EXPLOIT→deny, kill env→deny, kill file→deny, RECON in-scope→allow sin prompt, EXPLOIT in-scope + tty `y`→approved, cada decisión escribe exactamente una línea JSONL.

## Known Gaps / Open Questions

- {gap.toctou}: **TOCTOU resolve→connect no cerrado** (D-008, NG-2, R-1). El socket real no se intercepta. **Upgrade-path:** gating a nivel de socket (custom resolver / `socket` wrapper / pinning de IP validada y forzar la conexión a esa IP). Aceptado para el lab `127.0.0.1`.
- Gap-redirect: la revalidación del host **post-redirect HTTP** depende de un hook en el `core.py` de http_probe/dir_brute/sqli_probe (httpx). Opciones: `follow_redirects=False` y re-`enforce` por salto, o un event-hook de httpx que llame a `resolve_and_check` en cada redirect. **Open question** para el implementador: ¿qué tools siguen redirects hoy? (codebase-navigator: confirmar comportamiento de `follow_redirects` en cada `core.py`).
- Gap-dns-timeout: `socket.getaddrinfo` no tiene timeout nativo simple; si la resolución cuelga, la acción cuelga. **Open question:** ¿hace falta envolver la resolución en un timeout (thread/signal) o el lab `127.0.0.1` lo hace irrelevante? (probable: irrelevante para el lab; documentar).
- Gap-port-default: cuando el target es un host sin puerto (`localhost`) o una URL sin puerto explícito (`http://127.0.0.1/`), ¿se asume el puerto por defecto del esquema (80/443) o se valida solo el host? Decisión recomendada: validar host; si la allowlist tiene entradas `host:port`, una entrada `host` sola hace match de cualquier puerto de ese host. Confirmar la semántica con el PM si se quiere estricto-por-puerto.
- Gap-audit-rotation: el JSONL append-only crece sin límite y no rota. Fuera de scope (NG-4); upgrade-path = rotación por tamaño/fecha en una slice futura.
- Open: naming definitivo del export (`guard` vs `guarded`). Resuelto a nivel de contrato (decorador parametrizado por `risk`); el alias literal es decisión cosmética del implementador.

## PLANNING COMPLETE
