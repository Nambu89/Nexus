---
name: design-doc
description: Use when escribes un documento de diseño o arquitectura ANTES de implementar (la fase Research+Design del RPI) — produce docs/design/YYYY-MM-DD-<topic>.md con formato de seccion-fija + front-matter + token-references {namespace.key} + Do/Don't-con-razon + Iteration Guide + Known Gaps + Non-Goals(>=1) + Decisions D-NNN. La consume system-architect; el hook spec-validator la valida.
---

# Skill: Design Doc

> Autoría de documentos de diseño/arquitectura con un formato fijo, parseable y verificable. Un design-doc es a la vez documentación para el humano Y el prompt que un subagente consume directamente, sin traducción.

Principio rector: **"Los tokens dan al agente los valores exactos; la prosa le dice POR QUÉ esos valores existen y cómo aplicarlos."** El bloque estructurado es normativo; la prosa da el porqué.

## Cuándo usar esta skill

- Antes de cualquier implementación no trivial: el PM invoca a `system-architect` para producir el design-doc, que después pasa por `plan-checker`.
- Cuando hay que decidir entre 2-3 enfoques arquitectónicos y dejar la decisión por escrito y referenciable.
- Cuando el diseño toca el schema de la DB de findings, el modelo Ollama del agente, una nueva tool de pentest, o una nueva ruta en el pipeline de agentes (cambios que requieren diseño previo).

## Dónde se escribe

`docs/design/YYYY-MM-DD-<topic>.md` — un fichero por tópico, datado. Es el único lugar donde escribe `system-architect`.

## Interrogación antes de spec (gate previo)

Antes de redactar, haz exploración silenciosa del código (no preguntes lo que el código ya revela) y clasifica los requisitos:

- **KNOWN**: lo que ya está confirmado por el código/el usuario.
- **ASSUMED**: lo que asumes y debe validarse.
- **UNKNOWN**: lo que falta por decidir.

Después, **una pregunta por mensaje** (multiple-choice con opción recomendada), priorizando arquitectura > comportamiento > naming, con un tope de ~10 preguntas. Termina proponiendo **2-3 enfoques con pros/contras/esfuerzo/riesgo** y una recomendación. Para el flujo de exploración/brainstorm más amplio, REFERENCIA `superpowers:brainstorming` — no lo recrees aquí.

## Front-matter obligatorio

Todo design-doc empieza con front-matter YAML:

```yaml
---
version: alpha            # alpha | beta | stable
name: <topic-kebab>
description: <una frase densa que captura la esencia/intención en una lectura>
status: draft             # draft | approved | superseded
date: YYYY-MM-DD
owner: system-architect
---
```

## Secciones obligatorias y EN ORDEN

El validador (`spec-validator`) comprueba presencia y orden. Schema fijo:

1. **Overview** — qué es, en 2-4 frases. El problema y el resultado deseado.
2. **Goals** — objetivos medibles (lista).
3. **Non-Goals** — **mínimo 1**. Lo que este diseño NO cubre (combate el scope creep).
4. **Context / Constraints** — restricciones del stack (Python, httpx, Ollama/qwen3:8b, SQLite de findings), datos disponibles, scope del lab de pentest.
5. **Decisions** — decisiones numeradas `D-NNN` con **rationale**. Cada una: `D-001: <decision> — porque <razón>`. Son referenciables desde el plan, el código y los commits. Las decisiones bloqueadas por el usuario se marcan y son no-negociables.
6. **Interfaces / Data Contracts** — firmas Python, tipos, schema de findings, formato de payloads. Usa token-references (abajo).
7. **Do's and Don'ts** — reglas con RAZÓN (ver patrón abajo).
8. **Risks** — riesgos con mitigación.
9. **Iteration Guide** — procedimiento para que un subagente edite el doc o el código asociado (ver abajo).
10. **Known Gaps / Open Questions** — lo que NO cubre y lo incierto. Obligatoria — evita la confianza alucinada.

Secciones desconocidas: se conservan con WARNING. Secciones duplicadas: se rechazan.

## Token-references

Refiere valores/decisiones compartidas por nombre simbólico en vez de repetir el valor: `{namespace.key}`. Define todos los tokens en un bloque canónico por doc; el validador comprueba que cada referencia resuelve (no hay `{token}` colgante).

Ejemplos para Nexus:
- `{tool.timeout}` — `httpx timeout=10.0` (segundos).
- `{lab.allowlist}` — `['127.0.0.1:3000','127.0.0.1:8081','127.0.0.1:8082','127.0.0.1:9091']`.
- `{agent.model}` — `qwen3:8b` (modelo Ollama por defecto).
- `{finding.severity_levels}` — `['critical','high','medium','low','info']`.

Variantes de estado: `{tool.http_probe}-stale` para referirse a resultados cacheados de una probe.

## Patrón Do's and Don'ts con razón

Cada regla lleva su porqué (una regla con rationale es más difícil de racionalizar para un implementador):

```markdown
- DO: persiste cada finding en la DB antes de reportarlo — porque el agente reportero lee de la DB local, no del resultado en memoria, y así sobrevive a reinicios del agente.
- DON'T: NO aceptes un target arbitrario sin validar la allowlist — porque una tool sin gate puede apuntar contra producción o sistemas reales.
- DON'T: NO ejecutes acciones de explotación sin gate de aprobación HITL — porque pentest-safety exige aprobación humana para acciones intrusivas.
```

## Iteration Guide (procedimiento embebido)

Incluye siempre una guía operativa para el siguiente agente:

```markdown
## Iteration Guide
- Trabaja UNA pieza a la vez (una tool, un agente, una tabla de findings).
- Refiere componentes y tokens por nombre directamente ({tool.timeout}, {agent.model}).
- Añade variantes nuevas como entradas separadas, no reescribas las existentes.
- Tras cada edición del doc, valida el schema con spec-validator.
- Cierra cada flujo de punta a punta antes de pasar al siguiente: cobertura parcial es peor que ninguna.
```

## Definition of Done del design-doc

- Front-matter presente y completo.
- Las 10 secciones presentes y en orden.
- `Non-Goals` con >= 1 entrada.
- Cada `D-NNN` con rationale; IDs únicos.
- Sin `{token.reference}` colgante.
- `Known Gaps` no vacía.
- Auto-revisado por el autor antes de pasarlo a `plan-checker`.

## Frontera
Esta skill produce SOLO el documento. NO implementa código. La generación del plan ejecutable a partir del diseño aprobado vive en `superpowers:writing-plans` (REFERENCIA, no recrear). El gate previo a implementar es `plan-checker`.
