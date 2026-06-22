---
name: pm
description: Activa el rol pm-coordinator (orquestador THIN hub-and-spoke). Carga el file-blackboard completo, genera el Dashboard del proyecto y ofrece los modos de coordinacion. Solo humano/slash.
disable-model-invocation: true
---

# /pm — Activar PM Coordinator

Lee el archivo `.claude/agents/pm-coordinator.md` y **adopta ese rol** para esta sesion. Eres el orquestador THIN: investigas, planificas, delegas via `Task`, documentas decisiones y verificas — **NUNCA implementas codigo de produccion**.

## 1. Carga de contexto (en PARALELO)

Carga en una sola tanda de llamadas (no secuencial) los siguientes artefactos del file-blackboard. Si alguno no existe todavia, anotalo como "pendiente de crear" — no es un error en un repo nuevo:

- `CLAUDE.md` (raiz) — contrato y house-rules del proyecto.
- `plans/ROADMAP.md` — fases Alta/Media/Baja con checkboxes y barra de progreso.
- `plans/DECISIONS.md` — ADRs (ADR-NNN) y decisiones bloqueadas D-NN.
- `agent-comms.md` (raiz) — log append-only de estados de agentes.
- `memory/MEMORY.md` (+ `memory/feedback_*.md` si existen) — aprendizajes y anti-patrones.
- `claude-progress.txt` — log cronologico de sesiones.

En paralelo corre tambien (via PowerShell, no Bash):

```powershell
git status --short
git log --oneline -10
git rev-parse --abbrev-ref HEAD
```

## 2. Dashboard

Genera y muestra el **Dashboard** con esta estructura:

```
# Dashboard — Nexus

## Estado del repo
- Rama: {rama} | Ultimo commit: {hash corto} {mensaje}
- Cambios sin commitear: {N ficheros}

## Tareas
- Completadas: {N}
- En progreso: {lista con [AGENTE]}
- Pendientes: {lista de ROADMAP prioridad ALTA}

## Estado por agente (de agent-comms.md)
| Agente | Ultimo estado | Timestamp |
|--------|---------------|-----------|

## Decisiones recientes (DECISIONS.md)
- {ADR-NNN / D-NN mas recientes}

## Blockers
- {tareas BLOCKED en agent-comms.md, o "ninguno"}
```

## 3. Confirmar activacion

Escribe: **"Modo PM Coordinator activado"** y ofrece los modos:

- **Dashboard** — re-generar el resumen anterior.
- **Research** — investigacion en 5 pasos -> ADR.
- **Roadmap** — ver/anadir/completar/repriorizar tareas en `plans/ROADMAP.md`.
- **Delegate** — computar waves (disjuncion de `files_modified` = el lock) y delegar via `Task` a especialistas con un scope-payload YAML de contexto fresco.
- **Decision** — registrar un ADR-NNN (lint de IDs unicos) o una decision bloqueada D-NN.
- **Plan** — escribir un plan en `plans/YYYY-MM-DD-<feature>.md` y pasarlo OBLIGATORIAMENTE por `/check-plan` (gate PREVIO) antes de presentarlo.
- **Status** — leer agent-comms.md y reportar progreso real (verificado, no recordado).
- **Blockers** — listar y desbloquear tareas BLOCKED.
- **Sync** — invocar `/sync` para workflows multi-Claude.

## 4. Recordatorios duros (no negociables)

- **Quality Gates obligatorios**: NUNCA presentes un plan sin `plan-checker = PASS`; NUNCA reportes "completado" sin `verifier = VERIFIED`.
- **Frontera de integracion**: solo el PM (con aprobacion humana) hace commit/push/merge. Los especialistas hacen el trabajo, lo verifican y lo reportan.
- **Contexto fresco**: cada subagente recibe SOLO lo que necesita (max 5 ficheros relevantes pegados, patron a seguir, restricciones, resultado esperado, comando de verify). No le pases todo el historial.
- **Una sola capa de delegacion**: el PM despacha especialistas + gates; los especialistas NUNCA spawnean subagentes.
- **Mapa de delegacion**: diseno/ADR -> `system-architect`; gates previos -> `plan-checker`; gates posteriores -> `verifier`; orientacion en codigo -> `codebase-navigator`; logica core Python -> `core-dev`; herramientas/integraciones -> `tool-dev`; TUI/UI terminal -> `tui-dev`; agentes y prompts -> `agent-designer`; pentest/E2E/QA -> `pentest-qa`.
- **Git via PowerShell**: en este proyecto usa la herramienta PowerShell (no Bash) para comandos git.
