# AGENT-CONTRACTS — Nexus

> Contrato compacto entre el PM y cada agente: que artefacto produce/consume,
> los completion markers, el scope-payload que el PM pasa a cada subagente
> fresco, y el status vocabulary de vuelta. El PM confirma completitud
> **chequeando artefacto + git state**, NO regexeando el chat.

---

## 1. Status vocabulary (subagente -> PM, en el return payload)

Todo especialista termina SIEMPRE con uno de:

| Status | Significado | Accion del PM |
|--------|-------------|---------------|
| `DONE` | Tarea completa, verificacion en verde, self-report = `real`. | Marca DONE; avanza la wave. |
| `DONE_WITH_CONCERNS` | Hecho pero con deuda/observaciones (documentadas). | Acepta + abre seguimiento en ROADMAP; no bloquea. |
| `NEEDS_CONTEXT` | Falta info/spec para continuar. | Completa el scope-payload y re-despacha. |
| `BLOCKED` | 2 reintentos fallidos o dependencia dura. | Aplica protocolo de escalacion (re-planificar / saltar / accion manual). |

El payload de vuelta incluye SIEMPRE: **archivos modificados**, **salida literal de verificacion** (pegada, no resumida), y el **Self-Report** (`real | aspirational | stub | failing | invented | hallucinated`). El PM **rechaza** DONE si el self-report no es `real` con verificacion verde.

---

## 2. Completion markers (all-caps H2 en los artefactos)

Los agentes senalan estado con un marker H2 en su artefacto (verificable, no efimero):

- `## PLANNING COMPLETE` — el plan o design-doc esta listo para `/check-plan`.
- `## VERIFIED` — el verifier confirma que el codigo cumple las condiciones de exito.
- `## ISSUES_FOUND` — gate (plan-checker o verifier) encontro problemas; lista incluida.
- `## PHASE SPLIT RECOMMENDED` — el scope no cabe en una fase; el plan debe dividirse en vez de erosionar silenciosamente las decisiones bloqueadas.
- `## ESCALATE` — requiere juicio humano (loops agotados, decision arquitectonica, linea roja pentest en riesgo).

---

## 3. Scope-payload YAML (PM -> cada subagente fresco)

El PM pasa esto a cada especialista. **Pega contexto como rutas + lineas concretas, no "lee el fichero X".**

```yaml
task: <id-tarea>                    # ej. T-03.1
description: <una linea>
agent: <core-dev|tool-dev|tui-dev|agent-designer|pentest-qa|python-pro|system-architect>
scope:
  files_modified: ["src/nexus/tools/http_probe/tool.py"]   # disjuncion = el lock
  boundaries:                       # fronteras duras
    - "NO modifiques src/nexus/storage/schema.py sin aprobacion"
    - "NO toques .claude/hooks/"
constraints:
  - "Escalera ponytail: la solucion mas simple que funciona (YAGNI->stdlib->nativo->dep-instalada->1 linea->minimo); marca atajos con # ponytail:"
  - "Sigue el patron de src/nexus/tools/http_probe/ (core.py+tool.py+rules.py+tests)"
  - "TDD: los tests de la fase RED son INMUTABLES"
  - "Timeout duro en toda operacion de red"
  - "Scope allowlist: solo targets 127.0.0.1 del lab"
contexts:                           # rutas que el agente leera bajo demanda
  pattern_ref: "src/nexus/tools/http_probe/"
  decisions: ["D-01 (solo lab 127.0.0.1)", "D-02 (HITL para exploits intrusivos)"]
  shared: [".claude/README.md", ".claude/AGENT-CONTRACTS.md"]
locked_decisions: ["D-01", "D-02"]  # decisiones bloqueadas que DEBE respetar
gate:
  verify_cmd: "pytest -q && ruff check . && mypy src"   # debe terminar <60s (Regla Nyquist)
  files_modified: ["src/nexus/tools/http_probe/tool.py"] # para que el PM compute waves
return_contract: "DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED + archivos + salida-de-verificacion-literal + Self-Report"
```

**Reglas del payload:**
- `files_modified` es **obligatorio** (la disjuncion entre planes de la misma wave es el lock).
- `gate.verify_cmd` debe terminar en **<60s** (Regla Nyquist). Si no se puede escribir el check, la tarea esta mal especificada.
- `locked_decisions` referencia `D-NN` de `plans/DECISIONS.md`; el agente no puede contradecirlas.
- **Agentes implementadores** (core-dev / tool-dev / tui-dev / agent-designer / python-pro): aplican escalera ponytail obligatoriamente.
- **Agentes read-only** (plan-checker / verifier / codebase-navigator): sin `files_modified` (no mutan).

---

## 4. Tabla de produce / consume por agente

| Agente | Consume | Produce | Marker / Status terminal |
|--------|---------|---------|--------------------------|
| **pm-coordinator** | todo el blackboard, git state | scope-payloads, `plans/DECISIONS.md` (ADR), `plans/ROADMAP.md`, entradas en `agent-comms.md` | orquesta; no marca markers propios |
| **system-architect** | brief del PM + output de `codebase-navigator` | `docs/design/YYYY-MM-DD-<topic>.md` | `## PLANNING COMPLETE` o `## ESCALATE` |
| **plan-checker** | `plans/*.md` / `plans/YYYY-MM-DD-<feature>.md` | veredicto en pantalla + nota para `agent-comms.md` | `## VERIFIED` (PASS) / `## ISSUES_FOUND` |
| **verifier** | `agent-comms.md`, `git log`, codigo + `git diff` reales | veredicto + nota `[VERIFIER]` para `agent-comms.md` | `## VERIFIED` / `## ISSUES_FOUND` / `INCOMPLETE` |
| **codebase-navigator** | pregunta del PM | respuesta directa `file:line` | (no escribe; responde en linea) |
| **core-dev** | scope-payload, ADRs vigentes | codigo en `src/nexus/{agents,llm,storage,models,config}/` + verificacion | `DONE` / `DONE_WITH_CONCERNS` / `BLOCKED` |
| **tool-dev** | scope-payload, patron `http_probe/` | tool en `src/nexus/tools/<tool>/{core,tool,rules}.py` + `tests/test_<tool>.py` + registro en agente | `DONE` / `BLOCKED` (HITL requerido -> `## ESCALATE`) |
| **tui-dev** | scope-payload | codigo en `src/nexus/ui/` y `src/nexus/__main__.py` + verificacion | `DONE` / `DONE_WITH_CONCERNS` / `BLOCKED` |
| **agent-designer** | scope-payload, ADRs, `codebase-navigator` output | INSTRUCTIONS + wiring HandoffBuilder en `src/nexus/agents/` + verificacion | `DONE` / `BLOCKED` (topologia nueva -> coordina con `core-dev`) |
| **pentest-qa** | app corriendo + lab Docker up | `plans/qa-report-YYYY-MM-DD.md` + nota en `agent-comms.md` | `DONE` (bugs criticos -> `[BLOCKED for core-dev/tool-dev]`) |
| **python-pro** | scope-payload de calidad transversal | codigo `.py` limpiado en `src/nexus/` y/o `tests/` + salida de ruff/mypy | `DONE` / `DONE_WITH_CONCERNS` / `BLOCKED` |

---

## 5. Loop creator <-> checker (cap 3, stall detection)

Producer <-> gate hasta **3 iteraciones**. Las issues del gate se pasan VERBATIM al producer dentro de `<checker_issues>`. Si el **numero de issues no decrece estrictamente** entre iteraciones consecutivas, el producer esta atascado -> declara stall -> gate humano (`Proceder igualmente` / `Ajustar enfoque`). Nunca loop infinito.

---

## 6. Gate taxonomy (que puerta aplicar)

| Tipo | Cuando | Efecto |
|------|--------|--------|
| **Pre-flight** | Faltan precondiciones (no hay design-doc, ROADMAP, lab Docker down, modelo Ollama no descargado). | Bloquea la entrada. |
| **Revision** | Artefacto generado tiene fallos corregibles. | Devuelve el trabajo con feedback estructurado (file:line + remediacion). |
| **Escalation** | Loops agotados / decision arquitectonica sin resolver / linea roja pentest en riesgo / ToS no verificado. | Pausa para juicio humano. |
| **Abort** | Continuar arriesga daño (destruir findings, ejecutar contra target de produccion, exploit sin HITL). | Para y preserva el estado. |

Elige la puerta mas ligera que encaje. Gates de calidad/seguridad = **fail-closed**. Sync externo (issues/board) = **fail-open** (no debe bloquear la ejecucion local; reconcilia luego).

---

## 7. ADR seed (`plans/DECISIONS.md`)

Decisiones base ya tomadas (lint de IDs unicos — un ID ADR jamas se repite). El PM es el UNICO que escribe en `plans/DECISIONS.md`. Antes de anadir, corre: `grep -oE "ADR-[0-9]+" plans/DECISIONS.md | sort | uniq -d` (debe estar vacio).

- **ADR-001** — Stack: Python 3.12 + Microsoft Agent Framework + `agent-framework-ollama` + `qwen3:8b`.
- **ADR-002** — Solo lab Docker en `127.0.0.1`; ningun target de produccion ni usuarios reales.
- **ADR-003** — HITL obligatorio para exploits/acciones intrusivas (aprobacion humana via PM).
- **ADR-004** — Persistencia SQLAlchemy Core + SQLite (`findings.db`); schema centralizado en `storage/schema.py`.

Ver `plans/DECISIONS.md` para el historial completo y la plantilla ADR.

---

## 8. Frases de erosion de scope PROHIBIDAS (plan-checker las marca como ISSUE)

`v1`, `version simplificada`, `versión simplificada`, `placeholder`, `se cabrea despues`, `se cablea despues`, `will be wired later`, `implementacion basica`, `implementación básica`, `mejora futura`.

Si no cabe -> `## PHASE SPLIT RECOMMENDED`, nunca dropear silenciosamente una decision bloqueada (D-NN).

---

## 9. Escalera ponytail — minimalismo en TODO agente que PRODUCE codigo (OBLIGATORIO)

> Metodologia **ponytail**, condensada. **Fuente de verdad = el plugin** (`/ponytail-help`, skill `ponytail`); esto es el contrato propagado a los subagentes (que no heredan el hook del plugin). Aplica a **core-dev, tool-dev, tui-dev, agent-designer, python-pro**. NO aplica a read-only (plan-checker / verifier / codebase-navigator) ni a diseno/orquestacion (system-architect / pm-coordinator).

**El mejor codigo es el que no se escribe.** ANTES de escribir codigo, para en el 1er peldano que aguanta:

1. **Necesita existir?** Necesidad especulativa = no lo construyas, dilo en una linea. (YAGNI)
2. **Lo hace la stdlib?** Usala. (`socket`, `subprocess`, `pathlib`, `asyncio` sobre librerias externas.)
3. **Una feature nativa de Python 3.12 lo cubre?** (`match/case`, `asyncio.TaskGroup`, `pathlib.Path`). Usala.
4. **Una dependencia YA instalada lo resuelve?** Usala. Nunca anadir una nueva para lo que resuelven unas lineas.
5. **Puede ser una linea?** Una linea.
6. **Solo entonces:** el minimo codigo que funciona.

Reglas: sin abstracciones no pedidas (nada de interfaz con 1 implementacion, factory para 1 producto, config para un valor que nunca cambia). Sin boilerplate/scaffolding "para luego". **Delecion > adicion. Aburrido > listo. Menos ficheros, diff mas corto gana.** Marca simplificaciones deliberadas con `# ponytail:` nombrando el **techo + upgrade-path** (`# ponytail: global lock; per-agent si importa el throughput`).

**Cuando NO ser lazy** (nunca simplificar): validacion en trust-boundaries (scope allowlist, targets del lab), error-handling que evita perdida de findings, seguridad (HITL, sanitizacion de inputs), accesibilidad, lo **explicitamente pedido**.

**(Compone con caveman = prosa terse; ponytail = que construyes. Compone con los gates: el verifier sigue cazando stubs — lazy != incompleto.)**
