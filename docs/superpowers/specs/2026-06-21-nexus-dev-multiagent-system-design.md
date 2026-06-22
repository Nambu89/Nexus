---
title: Sistema de desarrollo multiagéntico para Nexus (Task 1)
date: 2026-06-21
status: approved-design
scope: Task 1 — portar + adaptar el sistema dev de world_wide_project a Nexus
out_of_scope: Task 2 — mejoras del producto de pentest (spec aparte)
---

# Sistema de desarrollo multiagéntico para Nexus

## 1. Overview

Nexus es una plataforma de **adversary emulation / pentesting** orquestada por agentes
LLM locales vía **Ollama** (Microsoft Agent Framework + `agent-framework-ollama`,
`qwen3:8b` con tool-calling). Las pruebas se ejecutan **solo contra entornos de test /
preproducción con datos mockeados o falsos** (lab Docker en `127.0.0.1`).

El trabajo total son **dos subsistemas independientes**:

- **Task 1 (este spec):** capa `.claude/` de *desarrollo* — agentes Claude Code que
  *construyen* Nexus (PM, arquitecto, especialistas, gates de calidad, blackboard).
  Portado del sistema probado de `world_wide_project` (WWP), remapeado al stack
  Python/pentest.
- **Task 2 (spec posterior):** mejoras del *producto* de pentest en runtime — modelo de
  estado PTT, roles de agente convergentes, policy-gateway de seguridad en código. NO se
  aborda aquí salvo para sembrar decisiones y guardrails que Task 2 consumirá.

**Decisión de secuencia (aprobada):** Task 1 primero. El andamiaje de gates + blackboard
mejora la calidad con la que después se construye Task 2.

## 2. Goals

- Reproducir el ADN de orquestación de WWP en Nexus: ciclo **RPI**
  (Research → Plan → Check → Implement → Verify), **gates fail-closed**, **wave scheduler**
  con file-locking por disjunción, **blackboard** durable y **contratos de agente**.
- **PM como único interfaz humano** (ver §3). El usuario habla solo con el PM.
- Remapear agentes/comandos/skills/hooks al stack Python+pentest, sin arrastrar lastre
  TS/MapLibre/Turso/connectors/AGPL/CII de WWP.
- Sembrar guardrails de seguridad de pentest (`pentest-safety`) que Task 2 convertirá en
  un policy-gateway de código.

## 3. Non-Goals

- NO tocar `src/` ni el producto de pentest en runtime (eso es Task 2).
- NO migrar de Microsoft Agent Framework a LangGraph/CrewAI (decisión diferida a Task 2).
- NO integrar herramientas ofensivas nuevas (nikto, sqlmap, metasploit…) — Task 2.

## 4. Principio rector: PM como hub único

El **`pm-coordinator`** es el **único agente con el que se comunica el usuario** y el único
que mantiene el conocimiento completo del proyecto. Modelo hub-and-spoke estricto:

- **El usuario habla solo con el PM.** Ninguna petición del usuario va directa a un
  especialista.
- **El PM carga el blackboard completo** al activarse (`/pm`): `CLAUDE.md`,
  `plans/ROADMAP.md`, `plans/DECISIONS.md`, `agent-comms.md`, `memory/MEMORY.md`, más
  `git status/log`. Genera un Dashboard del estado del proyecto.
- **El PM orquesta**, no implementa producto. Investiga, diseña (delega a
  `system-architect`), planifica, computa waves, despacha especialistas vía `Task` con
  **scope-payload** fresco (cada subagente recibe ~100% de ventana limpia; el PM se queda
  en ~15%).
- **El PM es el dueño de los gates**: nunca presenta un plan sin `plan-checker = PASS`;
  nunca declara "hecho" sin `verifier = VERIFIED`.
- **El PM es la frontera de integración**: solo el PM hace commit/push (`/commit`).
- **El PM mantiene el blackboard**: registra ADRs en `DECISIONS.md`, marca el `ROADMAP.md`,
  cristaliza lecciones en `memory/`.

Flujo: `Usuario → PM → (system-architect | plan-checker | especialistas | verifier | qa) → PM → Usuario`.

## 5. Roster de agentes (11)

Tier de modelo entre paréntesis. RO = read-only (sin Write/Edit).

| Agente | Tier | RO | Dominio / responsabilidad |
|---|---|---|---|
| `pm-coordinator` | Opus | no | Orquestador thin (§4). Único interfaz humano. No implementa producto. |
| `system-architect` | Opus | docs-only | Fase Research+Design del RPI. Solo escribe `docs/design/YYYY-MM-DD-<topic>.md`. Interrogación-antes-de-spec. Marcadores `## PLANNING COMPLETE` / `## ESCALATE`. |
| `plan-checker` | Opus | **sí** | Gate PREVIO. Audita planes en 5 dimensiones (cobertura, completitud, dependencias, scope, riesgos). Emite `## VERIFIED` (PASS) / `## ISSUES_FOUND`. |
| `verifier` | Sonnet | **sí** | Gate POSTERIOR. Verificación goal-backward 5 pasos sobre código real (no claims). Corre build/tests/lint <60s. Emite `## VERIFIED` / `## ISSUES_FOUND` / `INCOMPLETE`. |
| `codebase-navigator` | Haiku | **sí** | Mapa del repo. Responde "dónde está X / quién llama a Y" con `file:line`. |
| `core-dev` | Sonnet | no | `src/nexus/{config,llm,storage,models,agents}`: orquestación HandoffBuilder, cliente Ollama + middleware, persistencia SQLite, modelo Finding. |
| `tool-dev` | Sonnet | no | `src/nexus/tools/<tool>/`: wrappers pentest siguiendo el patrón normalizado (`core.py` lógica pura + `tool.py` `@tool` + persistencia + `rules.py` severidad). |
| `tui-dev` | Sonnet | no | `src/nexus/ui/`: paneles Rich, timeline, streaming de eventos del workflow. |
| `agent-designer` | Sonnet | no | Diseña prompts/roles/handoffs de los **agentes pentest de runtime** (Triage, Web, Creds, Network, Reporter…). Re-implementa metodología de la investigación; no copia fuente con licencia restrictiva. |
| `pentest-qa` | Sonnet | no | E2E CLI contra el lab Docker (`nexus recon/pentest` vs Juice Shop/DVWA/WebGoat/DVNA). Detecta, no arregla. Reporta a `plans/qa-report-YYYY-MM-DD.md`. |
| `python-pro` | Sonnet | no | Calidad Python transversal: tipos, ruff/mypy, idioms, async/pytest. Apoya a los especialistas cuando hay deuda de calidad. |

Cada especialista tiene un toolset acotado y los guardrails de su dominio. Ningún
especialista habla con el usuario; reportan al PM con el **return contract** (§6.3).

## 6. Orquestación

### 6.1 Ciclo RPI (fail-closed)

```
Research+Design (system-architect) → docs/design/YYYY-MM-DD-<topic>.md
   ↓
Plan (PM, skill writing-plans) → plans/YYYY-MM-DD-<feature>.md
   ↓
CHECK ==gate== plan-checker → PASS?  (si ISSUES_FOUND: PM corrige, re-check, máx 3 loops)
   ↓
Aprobación humana (vía PM)
   ↓
Implement (especialistas, en waves)
   ↓
VERIFY ==gate== verifier → VERIFIED?  (si ISSUES_FOUND: PM corrige / re-despacha, máx 3)
   ↓
(opcional) QA E2E (pentest-qa)
   ↓
/commit (solo PM)
```

Gates **fail-closed**: bloquean la entrega. La sincronización externa es fail-open.

### 6.2 Wave scheduler (file-locking por disjunción)

El PM computa waves de forma determinista a partir de `depends_on` + `files_modified`:

```
para cada task:
  if depends_on vacío: wave = 1
  else: wave = max(wave[dep] for dep in depends_on) + 1
  if un fichero aparece en 2+ tasks de la MISMA wave: subir la task posterior a la siguiente wave
```

La disjunción de `files_modified` = el lock. Dos agentes nunca editan el mismo fichero en
paralelo. El lock es implícito en la matemática del scheduling.

### 6.3 Scope-payload (PM → especialista) y return contract (especialista → PM)

Scope-payload YAML (contexto fresco, mínimo necesario):

```yaml
task: <id-corto>
description: <one-liner>
agent: core-dev | tool-dev | tui-dev | agent-designer | python-pro
scope:
  files_modified: ["src/nexus/tools/nmap/core.py"]   # disjunción = el lock
  boundaries: ["NO toques src/nexus/agents/pentest.py sin aprobación"]
constraints:
  - "Sigue el patrón de src/nexus/tools/http_probe/"
  - "Respeta guardrails de pentest-safety"
contexts:
  pattern_ref: "src/nexus/tools/<tool>/"
  decisions: ["ADR-001 (MS Agent Framework + Ollama)", "ADR-004 (lab aislado)"]
gate:
  verify_cmd: "pytest tests/ -q && ruff check . && mypy src"   # debe terminar <60s
return_contract: "DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED + files + salida-literal-de-verificación + Self-Report"
```

Return contract (inmutable):

- Status: `DONE` | `DONE_WITH_CONCERNS` | `NEEDS_CONTEXT` | `BLOCKED`.
- Ficheros modificados (paths literales).
- Salida de verificación (pegada literal, no resumida).
- Self-Report: `real | aspirational | stub | failing | invented | hallucinated`.
- El PM **rechaza** `DONE` si Self-Report ≠ `real` o la verificación no está en verde.

### 6.4 Detección de estancamiento

Máx **3 iteraciones** por gate. Si el nº de issues no decrece estrictamente entre ciclos
consecutivos → escalar a gate humano (vía PM): `Proceder igualmente` / `Ajustar enfoque` /
`Saltar`. Nunca loop silencioso; nunca el mismo enfoque >2x.

### 6.5 Frases prohibidas de erosión de scope

Si aparecen en un plan → ISSUE: `v1`, `versión simplificada`, `placeholder`,
`se cablea después`, `implementación básica`, `mejora futura`. Respuesta:
`## PHASE SPLIT RECOMMENDED` en vez de soltar silenciosamente una decisión bloqueada.

### 6.6 Taxonomía de gates (adoptada de gsd-core)

Los gates del §6.1 se clasifican según el modelo de 4 tipos de `gsd-core/references/gates.md`
(referencia §16). Más limpio que el ad-hoc de WWP:

1. **Pre-flight Gate** — valida precondiciones antes de empezar; bloquea la entrada si no se
   cumplen; no crea trabajo parcial. Ej.: existe el design doc antes de planificar.
2. **Revision Gate** — devuelve al productor con feedback específico; acotado por iteración
   (máx 3). **Stall detection** (§6.4): escala antes si el nº de issues no decrece entre
   ciclos. Ej.: plan-checker, verifier.
3. **Escalation Gate** — sube lo irresoluble al usuario (vía PM); pausa, presenta opciones,
   espera decisión humana.
4. **Abort Gate** — termina la operación para evitar daño/desperdicio; para en seco, preserva
   estado, reporta razón.

Heurística: empezar pre-flight; si el chequeo es tras producir trabajo → revision; si el loop
no resuelve → escalation; si continuar es peligroso → abort.

## 7. Blackboard (raíz del repo, versionado en git)

| Fichero | Escribe | Propósito |
|---|---|---|
| `CLAUDE.md` | PM | Stack Python/pentest, RPI, gates, ponytail escalera, **líneas rojas pentest** (solo test/preprod, datos mock, bind 127.0.0.1). |
| `plans/DECISIONS.md` | **solo PM** | ADRs. Seed §10. IDs únicos (lint). |
| `plans/ROADMAP.md` | PM | Fases con checkboxes + barra de progreso. |
| `memory/MEMORY.md` + `memory/feedback_*.md` | PM/especialistas | Lecciones, anti-patrones. Seed: `feedback_scope_allowlist.md`, `feedback_mock_data_only.md`, `feedback_hitl_exploit.md`. |
| `agent-comms.md` | todos (append-only) | Log inter-agente. Formato: `## [ISO-TS] [AGENTE] [STATUS] — msg`. Vocab: `DONE`🟢 `IN_PROGRESS`🟡 `BLOCKED`🔴 `NEEDS_REVIEW`📢. |
| `claude-progress.txt` | `/commit`, `/start` | Log cronológico de sesiones. |

## 8. Estructura `.claude/`

```
.claude/
├── README.md                 # guía maestra del sistema (roster, RPI, blackboard, comandos, hooks, quickstart)
├── AGENT-CONTRACTS.md         # markers, scope-payload YAML, status vocab, produce/consume, gates, frases prohibidas, ponytail
├── SECRETS.md                 # política de secretos (.env nunca commit, nunca en command strings)
├── agents/                    # 11 .md (§5)
├── commands/                  # shims, todos disable-model-invocation:true (humano/slash-only)
│   ├── pm.md  design.md  check-plan.md  verify.md  navigate.md  start.md  prime.md
│   ├── core.md  tool.md  tui.md  agent.md  qa.md          # activadores de rol
│   └── test.md  commit.md  review.md  sync.md  handoff.md
├── skills/
│   ├── design-doc/SKILL.md         # formato fijo del design doc (10 secciones, front-matter, token-refs)
│   ├── tool-pattern/SKILL.md       # patrón wrapper pentest (core/tool/rules/tests, salida normalizada a Finding)
│   ├── ollama-agent/SKILL.md       # patrón agente Ollama (instructions, tool binding, middleware StripUnsupportedOllamaOptions)
│   ├── pentest-safety/SKILL.md     # NUEVA: scope allowlist, datos mock, HITL para exploit, no targets prod
│   ├── project-research/SKILL.md   # research en 5 pasos → ADR
│   ├── roadmap-manager/SKILL.md    # gestión de ROADMAP.md
│   └── write-handoff/SKILL.md      # handoff de continuidad entre sesiones
├── hooks/                     # Python (decisión D-1)
│   ├── bash_gate.py           # PreToolUse Bash: default-DENY → SAFE_COMMANDS allow-list → DENY
│   ├── block_read_gate.py     # PreToolUse Read/Edit/Write: sesión read-only no muta
│   ├── workflow_guard.py      # PreToolUse Edit/Write: warn (no bloqueante) si editas producto sin plan activo
│   ├── quality_check.py       # PostToolUse Write/Edit: corre ruff + mypy sobre .py editado (exit 0 siempre al inicio)
│   └── spec_validator.py      # PostToolUse Write/Edit: valida formato de docs/design/*.md y plans/*.md
├── settings.json              # permisos allow-list + 5 hooks wired
└── settings.local.json        # overrides de máquina (YA EXISTE — reusar/extender)
```

## 9. settings.json

- **Permisos (allow-list mínima):** `Read`/`Glob`/`Grep` en `**`. `Bash`: `ls cat head tail
  wc find grep rg git(status/log/diff/show/branch/add/commit/pull/fetch) python pip pytest
  ruff mypy docker docker-compose nmap`. **Deny:** `.env`, `.env.*`, `**/secrets/**`,
  `**/*.pem`, `**/*.key`, `**/id_rsa`.
- **Hooks:** los 5 de §8 cableados en PreToolUse/PostToolUse, invocados como
  `python .claude/hooks/<hook>.py`.
- **Plugins:** habilitar **ponytail** (refuerzo de minimalismo/YAGNI, ADR-006). Fork
  `Nambu89/ponytail` es byte-idéntico al oficial `DietrichGebert/ponytail`. Bloque:
  ```json
  {
    "extraKnownMarketplaces": { "ponytail": { "source": { "source": "github", "repo": "Nambu89/ponytail" } } },
    "enabledPlugins": { "ponytail@ponytail": true }
  }
  ```
  Equivalente vía CLI: `/plugin marketplace add Nambu89/ponytail` + `/plugin install
  ponytail@ponytail`. Node en PATH solo para la auto-activación (las skills/`/ponytail*`
  funcionan sin él). Windows soportado.

## 10. Decisiones (ADR seed para `plans/DECISIONS.md`)

- **ADR-001** — Stack runtime: Microsoft Agent Framework + `agent-framework-ollama`,
  modelo local `qwen3:8b` (fallback `mannix/llama3.1-8b-abliterated`). No LangChain.
- **ADR-002** — Orquestación runtime: `HandoffBuilder` (Triage → especialistas → Reporter).
  Reevaluación de PTT/LangGraph diferida a Task 2.
- **ADR-003** — Persistencia: SQLite + SQLAlchemy Core (`findings.db`), modelo `Finding`
  normalizado.
- **ADR-004** — Lab aislado: targets Docker bind-only `127.0.0.1`, datos sintéticos. **Solo
  test/preprod.** Ningún target de producción ni de usuarios reales.
- **ADR-005** — Sistema dev: hooks en Python (no Node), gates fail-closed, PM como único
  interfaz humano.
- **ADR-006** — Plugin `ponytail` habilitado (minimalismo/YAGNI) vía `Nambu89/ponytail`
  (idéntico al oficial).
- **ADR-007** — Taxonomía de gates de `gsd-core` (Pre-flight / Revision+stall / Escalation /
  Abort) adoptada como modelo de los gates del sistema dev (§6.6). `gsd-core` y WWP son las
  dos implementaciones de referencia; el código no se reutiliza (Node/TS), solo los patrones.
- **ADR-008** — `graphify` (fork de safishamsi/graphify, NetworkX knowledge-graph) marcado
  como referencia para **Task 2**: backend Ollama, MCP graph-query server, store DiGraph +
  `node_link_data` JSON + union-merge git, analítica de attack-graph, taxonomía de confianza
  EXTRACTED/INFERRED/AMBIGUOUS. No se integra en Task 1.

## 11. Decisiones de diseño embebidas (aprobadas)

- **D-1 Hooks en Python** (no Node): consistente con el stack, sin dependencia de node.
- **D-2 Gates fail-closed** idénticos a WWP.
- **D-3** `tsc` → `ruff` + `mypy` en quality_check; bash-gate SAFE_COMMANDS adaptados.
- **D-4** Skill `pentest-safety` nueva; sus guardrails se vuelven código (policy-gateway) en
  Task 2.
- **D-5** Alcance de implementación = `.claude/` totalmente poblado (prompts adaptados) +
  blackboard sembrado. `src/` intacto.
- **D-6** Habilitar plugin `ponytail` (§9, ADR-006).
- **D-7** Adoptar taxonomía de 4 gates de `gsd-core` (§6.6, ADR-007). Worktree-per-wave y
  checkpoints de `gsd-core` quedan **fuera** por YAGNI (dev solo, Windows; los handoffs ya
  cubren continuidad).

## 12. Git

Nexus **no es repo git** actualmente. El blackboard (DECISIONS/ROADMAP/agent-comms/progress)
y los gates dependen de git para durabilidad y para `/commit`, `/sync`, `git diff` del
verifier. **Remote autorizado:** `https://github.com/Nambu89/Nexus`. **Acción (en la fase de
implementación):** `git init`, `git remote add origin https://github.com/Nambu89/Nexus`,
verificar `.gitignore` (ya existe; excluir `.env`, `.venv`, `findings.db`, `*.log`,
`node_modules`), commit inicial del andamiaje `.claude/` + blackboard, y push a `main`.

## 13. Riesgos

- **Hooks Python en Windows:** verificar que el wiring `python .claude/hooks/...` resuelve
  el intérprete correcto (venv vs system). Mitigación: usar `python` de PATH y mantener los
  hooks zero-dependency (solo stdlib).
- **Doble sentido de "multiagéntico":** dev-system (Task 1) vs runtime pentest (Task 2). El
  `CLAUDE.md` y el README deben separarlos explícitamente para no confundir a los agentes.
- **Deriva de scope hacia Task 2:** el plan-checker debe rechazar tareas que toquen `src/`
  en la implementación de Task 1.

## 14. Criterios de éxito (verificables)

1. Existe `.claude/` con los 11 agentes, ~17 comandos, 7 skills y 5 hooks poblados.
2. `/pm` arranca, carga el blackboard y emite un Dashboard del estado de Nexus.
3. `/check-plan` y `/verify` ejecutan sus protocolos y emiten marcadores
   `## VERIFIED` / `## ISSUES_FOUND`.
4. Los 5 hooks Python corren sin error (bash_gate bloquea un `rm -rf`, quality_check corre
   ruff/mypy sobre un `.py` de prueba).
5. Blackboard sembrado: `CLAUDE.md`, `DECISIONS.md` (8 ADRs), `ROADMAP.md`, `MEMORY.md`,
   `agent-comms.md`, `claude-progress.txt`.
6. `git init` hecho, remote `Nambu89/Nexus` añadido, commit inicial del andamiaje y push.
7. Plugin `ponytail` habilitado en settings (`enabledPlugins`).

## 15. Out of scope → Task 2 (spec posterior)

Modelo de estado **PTT** (task tree sobre NetworkX `DiGraph`, patrón de `graphify`), roles
convergentes (Recon/Scan/Exploit-gated/PostExploit/Reflector), policy-gateway de seguridad en
código (allowlist de scope resuelto post-DNS, command guard, HITL, kill-switch, audit log),
herramientas ofensivas nuevas, reporting OWASP, AI red-teaming (Garak contra el propio LLM).
Evaluación de migración a LangGraph/LiteLLM `ollama_chat/`.

**Componentes de `graphify` a evaluar para Task 2** (ADR-008): backend Ollama (`llm.py`:
num_ctx/keep_alive/chunking/ThreadPool), MCP graph-query server (`serve.py`: query_graph,
get_neighbors, shortest_path, god_nodes) para que los agentes consulten un grafo compartido
de hosts→servicios→findings, persistencia `node_link_data` + git union-merge driver para
escrituras concurrentes, y analítica de attack-graph (god_nodes = pivote de mayor valor,
betweenness = chokepoint de lateral movement).

## 16. Referencias

- **world_wide_project (WWP)** — `C:\...\Proyectos\world_wide_project`. Implementación de
  referencia #1 del sistema dev (11 agentes, RPI, gates, blackboard, hooks). Origen del
  port.
- **gsd-core** — `https://github.com/Nambu89/gsd-core` (rama `next`; fork de
  `open-gsd/gsd-core`, 4.7k★). Implementación de referencia #2. Aporta: taxonomía de 4 gates
  (`gsd-core/references/gates.md`), contratos de handoff tipados (`agent-contracts.md`),
  wave scheduling, goal-backward verification, decision-capture IDs. MIT. Solo patrones (no
  código: Node/TS+Markdown).
- **ponytail** — `https://github.com/Nambu89/ponytail` (idéntico a `DietrichGebert/ponytail`,
  v4.7.0). Skill de minimalismo/YAGNI. MIT.
- **graphify** — `https://github.com/Nambu89/graphify` (idéntico a `safishamsi/graphify`,
  `graphifyy` en PyPI). Knowledge-graph sobre NetworkX. Referencia para Task 2. MIT.
- **Investigación de pentesting-IA** (Task 2): PentestGPT (PTT), HackingBuddyGPT, CAI,
  PentAGI, ReaperAI, Garak, Vulnhuntr; patrones de safety (allowlist, HITL, sandboxing) y
  wiring Ollama (`ollama_chat/` vía LiteLLM). Detalle en el spec de Task 2.
- **Repo de Nexus** — `https://github.com/Nambu89/Nexus` (destino de commits/push).
