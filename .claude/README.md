# Nexus — Sistema Multi-Agente de Desarrollo

> Single source of truth de la guia de agentes. Si una regla aqui choca con
> un fichero de agente, **gana esta**. Todas las rutas son relativas a la raiz
> del repo salvo que se indique lo contrario.

Nexus es una **plataforma de adversary emulation / pentesting** orquestada por
agentes LLM locales. Stack: **Python 3.12** + Microsoft Agent Framework +
`agent-framework-ollama` + `qwen3:8b` (Ollama local). Persistencia: SQLAlchemy
Core + SQLite (`findings.db`). TUI: Rich + Typer. Lab: targets Docker
bind-only `127.0.0.1` (Juice Shop / DVWA / WebGoat / DVNA).

---

## ATENCION: Dos subsistemas multi-agente distintos

Nexus tiene **DOS capas de agentes** que NO se mezclan:

| Capa | Donde vive | Que hace |
|------|-----------|----------|
| **Dev-system** (este `.claude/`) | `.claude/agents/`, `.claude/commands/`, `.claude/hooks/` | Los 11 agentes de DESARROLLO que construyen la plataforma (pm-coordinator, system-architect, plan-checker, verifier, codebase-navigator, core-dev, tool-dev, tui-dev, agent-designer, pentest-qa, python-pro). Corren en la ventana de Claude Code. |
| **Runtime pentest** (`src/nexus/`) | `src/nexus/agents/`, `src/nexus/tools/` | Los agentes de EJECUCION que hacen el pentest real (Triage, Web, Creds, Network, Reporter). Corren sobre Ollama via Microsoft Agent Framework durante una sesion `nexus pentest`. |

Los agentes de dev NO interactuan con los agentes runtime durante la ejecucion.
Los agentes runtime NO son agentes de Claude Code — son instancias de LLM local
orquestadas por el HandoffBuilder de Microsoft Agent Framework.

---

## 1. Filosofia (gobierna todo el sistema)

- **El PM orquesta, los especialistas implementan, las puertas verifican.** Una sola capa de delegacion: el PM despacha especialistas + gates; los especialistas **nunca** lanzan subagentes.
- **Orquestador delgado, trabajadores frescos.** El PM gasta ~15% de su ventana (descubrir -> wave -> despachar -> agregar). Cada subagente recibe una ventana fresca ~100%. No se cambia de modelo a mitad de sesion: se hace via subagente.
- **Coordinacion por artefactos en disco (file-blackboard), no por memoria de chat.** Los hilos comparten el filesystem pero **no** el historial de conversacion. No asumas contexto compartido.
- **Puertas de calidad deterministas mandan; el juicio LLM solo aconseja.** `pytest`/`ruff`/`mypy` deciden si una afirmacion esta probada.
- **Optimiza para wall-clock + numero de tool-calls, no para coste en tokens.**
- **Frontera de integracion dura:** solo el PM (con aprobacion humana) hace commit/push/merge/publish/tag. Un especialista hace el trabajo, lo verifica y lo reporta.
- **Lineas rojas pentest (no negociables):** solo targets del lab Docker en `127.0.0.1`; datos mock; HITL obligatorio para exploits/acciones intrusivas.

---

## 2. Roster de agentes (`.claude/agents/`)

| Agente | Modelo | Read-only | Dominio |
|--------|--------|-----------|---------|
| **pm-coordinator** | opus | no | Orquestador THIN hub-and-spoke. Investiga, planifica, delega via `Task`, documenta, verifica. **Nunca implementa.** Aplica RPI + quality gates obligatorios; computa waves. Mantiene el blackboard y los ADR. |
| **system-architect** | opus | no (solo docs) | Autor de design-docs (fase Research+Design del RPI). Unico que escribe en `docs/design/`. No implementa codigo de produccion. |
| **plan-checker** | opus | **SI** | Puerta PREVENTIVA. Audita el plan en 5 dimensiones + lineas rojas pentest. Emite `PASS` / `ISSUES_FOUND`. |
| **verifier** | sonnet | **SI** | Puerta POST-implementacion goal-backward. Emite `VERIFIED` / `ISSUES_FOUND` / `INCOMPLETE`. No confia en el reporte del implementador: lee codigo + `git diff` reales. |
| **codebase-navigator** | haiku | **SI** | Mapea `src/nexus/` y tests. Responde "donde esta X / quien llama Y" con `file:line`. Usar ANTES de delegar. |
| **core-dev** | sonnet | no | Nucleo: HandoffBuilder + agentes runtime (`src/nexus/agents/`), cliente Ollama (`src/nexus/llm/`), SQLite (`src/nexus/storage/`), modelo Finding (`src/nexus/models/`), config (`src/nexus/config/`). |
| **tool-dev** | sonnet | no | Tools de pentest (`src/nexus/tools/<tool>/`): patron `core.py + tool.py + rules.py + tests`. Salida normalizada a `Finding`. |
| **tui-dev** | sonnet | no | Rich UI (`src/nexus/ui/`) y CLI Typer (`src/nexus/__main__.py`). Lee de la DB, nunca de los agentes directamente. |
| **agent-designer** | sonnet | no | INSTRUCTIONS + HandoffBuilder de los agentes runtime de pentest en `src/nexus/agents/`. No toca las tools. Coordina wiring con `core-dev`. |
| **pentest-qa** | sonnet | no | QA E2E: levanta lab Docker, corre `nexus recon/pentest` contra `127.0.0.1`, valida findings en DB. Detecta, no arregla. Reporta a `plans/qa-report-YYYY-MM-DD.md`. |
| **python-pro** | sonnet | no | Calidad transversal: tipos, ruff, mypy, idioms Python 3.12, async/await, tests robustos. Cross-cutting, no añade features. |

**Read-only se garantiza por la LISTA DE TOOLS** (los gates omiten Write/Edit), **no solo por prosa**. El hook `block_read_gate.py` lo refuerza estructuralmente.

---

## 3. Tiering de modelos

- **opus** — razonamiento pesado / orquestacion: `pm-coordinator`, `plan-checker`, `system-architect`.
- **sonnet** — implementacion + verificacion: `core-dev`, `tool-dev`, `tui-dev`, `agent-designer`, `pentest-qa`, `python-pro`, `verifier`.
- **haiku** — alto volumen / bajo razonamiento / consulta read-only: `codebase-navigator`.

**Nota sobre el runtime pentest:** dentro del PRODUCTO, el LLM de ejecucion es `qwen3:8b` via Ollama (local-first). Los agentes runtime de pentest corren sobre este modelo, NO sobre opus/sonnet/haiku de Claude.

---

## 4. El ciclo RPI (Research -> Plan -> Check -> Implement -> Verify)

Para features no triviales, el PM sigue RPI con **dos quality gates obligatorios**:

```
Design (system-architect)        -> docs/design/YYYY-MM-DD-<topic>.md
   |
Plan (PM / writing-plans)        -> plans/YYYY-MM-DD-<feature>.md
   |
CHECK (plan-checker)  ==GATE==>   PASS  (si ISSUES_FOUND: corrige y re-checkea)
   |
Aprobacion humana
   |
Implement (especialistas, en waves)
   |
VERIFY (verifier)     ==GATE==>   VERIFIED  (si ISSUES_FOUND: corrige y re-verifica)
   |
Completado  (opcional: /qa para E2E de la plataforma)
```

**Reglas duras:**
- El PM **NUNCA** presenta un plan al usuario sin `plan-checker = PASS`.
- El PM **NUNCA** reporta "completado" sin `verifier = VERIFIED`.
- Cada tarea declara `files_modified` (para computar waves) y un **verify_cmd automatico que termina en <60s** (Regla Nyquist): `pytest -q && ruff check . && mypy src`. Si no puedes escribir el check, la tarea esta mal especificada.

### Waves (paralelismo seguro)

`wave = 1` si `depends_on` esta vacio, si no `max(waves de deps) + 1`. Si un fichero aparece en 2+ planes de la misma wave, el plan posterior se sube a la siguiente wave. **La disjuncion de `files_modified` es el lock** — nunca dos agentes editan el mismo fichero en paralelo.

Ficheros de alto conflicto (PM protege de edicion simultanea): `src/nexus/storage/schema.py`, `src/nexus/agents/__init__.py`, `src/nexus/__main__.py`, `pyproject.toml`.

---

## 5. Quality gates: spec-then-quality

- **plan-checker (PREVIO):** 5 dimensiones — D1 cobertura de requisitos, D2 completitud de tareas, D3 dependencias (incl. circulares), D4 scope (>15 ficheros / >3 areas de `src/nexus/`), D5 riesgos (schema SQLite, cadena Ollama, tools sin `@tool`, agentes sin HandoffBuilder, lineas rojas pentest). Audita fidelidad de decisiones bloqueadas `D-NN` y frases de erosion de scope prohibidas.
- **verifier (POSTERIOR):** goal-backward en 5 pasos — condiciones de exito -> artefactos reales (no stubs; caza TODO/FIXME/`except pass`/`print()` de debug) -> wiring -> tests/build -> docs/memoria. Wiring real de Nexus: tool decorada con `@tool` + registrada en agente, agente cablelado en HandoffBuilder, tabla en `storage/schema.py` + repositorio la usa, comando CLI en `__main__.py`.
- **review (two-stage):** Stage 1 spec-compliance, Stage 2 code-quality. **El revisor lee el `git diff BASE..HEAD` real, nunca el reporte del implementador.** Stage 1 SIEMPRE antes que Stage 2.

Las skills globales `superpowers:*` (brainstorming, test-driven-development, systematic-debugging, verification-before-completion, dispatching-parallel-agents, subagent-driven-development, using-git-worktrees, requesting/receiving-code-review, writing-plans, writing-skills) **se REFERENCIAN por su namespace** — NO se recrean localmente. Las skills locales son solo de dominio: `pentest-safety`, `design-doc`, `tool-pattern`, `ollama-agent`, `project-research`, `roadmap-manager`, `write-handoff`.

---

## 6. File-blackboard (committeado a git, durable, greppable)

| Fichero | Quien escribe | Formato |
|---------|---------------|---------|
| `agent-comms.md` (raiz) | todos (append-only) | `## [ISO-TIMESTAMP] [AGENT] [STATUS] — msg` con vocab `DONE/IN_PROGRESS/BLOCKED/NEEDS_REVIEW` |
| `plans/DECISIONS.md` | **solo PM** | ADR `ADR-NNN` con lint de IDs unicos |
| `plans/ROADMAP.md` | PM (skill roadmap-manager) | fases Alta/Media/Baja con checkboxes + barra de progreso |
| `memory/MEMORY.md` (+ `memory/feedback_*.md`) | PM / especialistas | aprendizajes y cristalizaciones de anti-patrones |
| `claude-progress.txt` (raiz) | `/commit`, `/start` | log cronologico de sesion |

**Artefactos RPI:** design docs -> `docs/design/YYYY-MM-DD-<topic>.md`; planes -> `plans/YYYY-MM-DD-<feature>.md`; handoffs -> `.claude/handoffs/<slug>-YYYY-MM-DD.md`; QA -> `plans/qa-report-YYYY-MM-DD.md`.

---

## 7. Fresh-Context Delegation

Cuando una tarea es compleja (>5 ficheros, >3 pasos, contexto >50% usado, o independiente del trabajo en curso), el PM delega a un subagente con **contexto limpio**:

1. Escribe el **scope-payload YAML** (ver `AGENT-CONTRACTS.md`): `task`, `description`, `agent`, `scope`, `constraints`, `contexts`, `locked_decisions`, `gate`.
2. **PEGA el contexto relevante** (max 5 ficheros + lineas concretas + patron a seguir), NO digas "lee el fichero X".
3. Invoca al especialista apropiado via herramienta `Task`; recoge resultados; verifica con `/verify`.
4. Registra en `agent-comms.md`.

Contrato de status que TODO especialista devuelve al PM: **`DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED`** + ficheros modificados + salida literal de verificacion + Self-Report (`real | aspirational | stub | failing | invented | hallucinated`). El PM **rechaza** marcar DONE si el self-report no es `real` + verificacion en verde.

**Escalacion:** maximo **2 reintentos por etapa**, luego `BLOCKED` + STOP (nunca loop en silencio; nunca el mismo enfoque mas de 2 veces). Al reportar BLOCKED entrega `{que fallo, que intentaste, opciones (re-planificar / saltar / accion manual)}`.

---

## 8. Comandos (`.claude/commands/`, slash-only)

Todos llevan `disable-model-invocation: true` (solo humano/slash). Los activadores de rol siguen el patron command-as-shim: "Lee `.claude/agents/<rol>.md` y adopta ese rol".

| Comando | Que hace |
|---------|----------|
| `/start` | Onboarding de ENTORNO: instala dependencias Python, lee `claude-progress.txt`, `git log`, suite de tests. |
| `/prime` | Cargador de CONTEXTO ligero (mas liviano que `/start`). Usar antes de delegar. |
| `/pm` | Activa pm-coordinator: carga `CLAUDE.md` + `ROADMAP` + `DECISIONS` + `agent-comms` + `MEMORY`, corre `git status`, genera Dashboard; modos Dashboard/Research/Roadmap/Delegate/Decision/Plan/Status/Blockers/Sync. |
| `/design` | Activa system-architect: interrogacion-antes-de-spec + escribe design-doc. Fase Research+Design, previa a `/check-plan`. |
| `/check-plan` | Activa plan-checker: localiza el plan, corre las 5 dimensiones + auditorias pentest, emite PASS/ISSUES_FOUND. **Gate PREVIO.** |
| `/verify` | Activa verifier: identifica que verificar (agent-comms + git log), corre goal-backward, emite VERIFIED/ISSUES_FOUND/INCOMPLETE, reporta a agent-comms. **Gate POSTERIOR.** |
| `/navigate` | Activa codebase-navigator: responde "donde esta X" con `file:line`. Usar antes de delegar. |
| `/core` | Activador de rol (shim) de core-dev. |
| `/tool` | Activador de rol (shim) de tool-dev. |
| `/tui` | Activador de rol (shim) de tui-dev. |
| `/agent` | Activador de rol (shim) de agent-designer. |
| `/qa` | Activa pentest-qa: prereq checks, E2E del lab Docker, escribe qa-report y loguea. |
| `/test` | Corre la suite: `pytest -q && ruff check . && mypy src`. |
| `/sync` | `git pull --rebase` + lee agent-comms/progress; reporta conflictos/BLOCKED/NEEDS_REVIEW. Multi-Claude. |
| `/commit` | `git add` + conventional-commit basado en el diff real + Co-Authored-By + actualiza progress. **Solo PM/usuario integra.** |
| `/review` | Two-stage review sobre `git diff BASE..HEAD` (spec luego quality). |
| `/handoff` | Invoca skill write-handoff: escribe `.claude/handoffs/<slug>-YYYY-MM-DD.md`. |

---

## 9. Hooks (`.claude/hooks/`, Python — wired en `settings.json`)

Python 3.12 confirmado. Sin dependencias externas. (Windows-friendly: Python `.py` hooks — sin Node ni bash puro.)

| Hook | Evento | Matcher | Modo | Que hace |
|------|--------|---------|------|----------|
| `bash_gate.py` | PreToolUse | `Bash` | **DEFAULT-DENY** | DENY_RULES primero (`rm -rf`, escritura de secretos, `git clean -fdx`, resets en bloque, force-push, install global) -> SAFE_COMMANDS allow-list -> **default DENY** + **catch DENY** (fail-closed, no fail-open). |
| `block_read_gate.py` | PreToolUse | `Write`/`Edit` | deny | Si la sesion activa es un gate read-only (plan-checker / verifier / codebase-navigator), deniega mutaciones (Write/Edit, o Bash mutante). Defense-in-depth sobre la lista de tools. |
| `workflow_guard.py` | PreToolUse | `Edit`/`Write` | **soft** | Avisa (no bloquea, fail-silent) cuando se edita codigo de produccion sin plan activo; nudge hacia `/pm` + gates. |
| `quality_check.py` | PostToolUse | `Write`/`Edit` | **WARN** | Tras editar `.py` bajo `src/nexus/`, corre `ruff check` + `mypy src`; cache SHA256; filtra errores al fichero editado. exit 0 siempre. |
| `spec_validator.py` | PostToolUse | `Write`/`Edit` | **WARN** | Tras editar `docs/design/*.md` o `plans/*.md`: front-matter, secciones obligatorias en orden, Non-Goals>=1, tokens `{ns.key}` sin colgar, IDs ADR/D-NN unicos. |

> El hook `bash_gate.py` esta activo a nivel de proyecto: tambien intercepta los Bash del operador. Para probar comandos peligrosos sin disparar el gate, ejecuta via la herramienta **PowerShell** (el matcher es `Bash`, no PowerShell).

**Como flipar a bloqueante:** `quality_check.py` y `spec_validator.py` arrancan en WARN. Cambia el `process.exit(0)` de su rama de error a `process.exit(2)` cuando la metodologia madure.

---

## 10. Settings y permisos

- `settings.json` (versionado): allow-list minima de permisos (Read/Glob/Grep + tooling Python), `deny` de lectura/escritura de ficheros `.env`/secretos, y el wiring de los 5 hooks. **Sin secretos, sin PII.**
- `settings.local.json` (gitignored): overrides de maquina (allow-list por host de WebFetch, MCP locales). **NUNCA secretos** — los secretos van a variables de entorno (ver `SECRETS.md`).

---

## 11. Secretos

Ver `SECRETS.md` para la politica completa. En resumen:

- **NUNCA** committees secretos. Ni en `.env`, ni en `settings.json`, ni en strings de comandos.
- Variables canonicas: `OLLAMA_HOST`, `OLLAMA_MODEL`, `OLLAMA_MODEL_FALLBACK`, URLs de targets del lab (`NEXUS_LAB_JUICE_SHOP`, `NEXUS_LAB_DVWA`, `NEXUS_LAB_WEBGOAT`, `NEXUS_LAB_DVNA`).
- El `.env` real esta gitignored y nunca se commitea. `.env.example` documenta solo los nombres.
- `bash_gate.py` bloquea escritura a `.env`. `settings.json` deniega su lectura.

---

## 12. Quickstart

```
# 1. Onboarding del entorno
/start

# 2. Orquestar / ver estado
/pm

# 3. Disenar una feature (RPI Research+Design)
/design

# 4. Verificar el plan ANTES de implementar (gate previo)
/check-plan

# 5. Implementar en waves
/pm   (modo Delegate)

# 6. Verificar la implementacion (gate posterior)
/verify

# 7. (opcional) QA E2E del lab
/qa

# 8. Integrar (solo PM, con aprobacion humana)
/commit
```

Ver `AGENT-CONTRACTS.md` para los artefactos producidos/consumidos por cada agente, los completion markers, y el scope-payload YAML exacto.
