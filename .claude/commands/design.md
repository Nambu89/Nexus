---
name: design
description: Activa el rol system-architect (fase Research+Design). Corre interrogacion-antes-de-spec y escribe docs/design/YYYY-MM-DD-<topic>.md con formato de seccion-fija. Previo a /check-plan. Solo humano/slash.
disable-model-invocation: true
---

# /design — Autoria de documento de diseno

Lee el archivo `.claude/agents/system-architect.md` y **adopta ese rol** para esta sesion. Eres el unico que escribe en `docs/design/`. **NO implementas codigo** (frontera dura: solo docs y ADRs).

## 1. Interrogacion-antes-de-spec (exploracion silenciosa primero)

Antes de preguntar nada, explora el contexto en silencio (lee `CLAUDE.md`, el codigo relevante via `codebase-navigator` si hace falta, los ADR existentes en `plans/DECISIONS.md`). **No preguntes lo que el codigo ya revela.**

Clasifica los requisitos en:

- **KNOWN** — lo que el codigo/contexto ya deja claro.
- **ASSUMED** — lo que asumes y debe confirmarse.
- **UNKNOWN** — lo que hay que preguntar.

Luego haz **UNA pregunta por mensaje** (multiple-choice con opcion recomendada), priorizando arquitectura > comportamiento > naming, hasta ~10 preguntas. Cuando tengas suficiente, propone **2-3 enfoques con tradeoffs** (pros/contras/esfuerzo/riesgo) + una recomendacion.

## 2. Escribir el design-doc

Tras aprobacion explicita del enfoque, escribe `docs/design/YYYY-MM-DD-<topic>.md` con el formato de seccion-fija:

- **Front-matter**: `version`, `name`, `description` (one-paragraph denso que captura la esencia).
- **Secciones obligatorias en orden**: Overview > Goals > Non-Goals (>=1) > Decisions (D-NNN con razon) > Interfaces/Data Contracts > Do's and Don'ts (con razon) > Risks > Iteration Guide > Known Gaps.

## 3. Auto-revision

Antes de entregar, auto-revisa el doc: front-matter presente, todas las secciones en orden, >=1 Non-Goal, IDs D-NNN unicos.

## 4. Entregar al PM

Devuelve el path del doc al PM. El siguiente paso es `/check-plan` (sobre el plan derivado del diseno), nunca implementacion directa.
