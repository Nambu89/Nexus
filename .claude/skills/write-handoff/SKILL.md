---
name: write-handoff
description: Use when terminas una fase, el contexto se acerca al límite, o el PM va a pasar el trabajo a un especialista — escribe .claude/handoffs/<slug>-YYYY-MM-DD.md con front-matter (name/date/project/branch/summary) y secciones de orden fijo (Resume-here / Goal / Key-findings / Gotchas / How-to-test / Repo-state / Open-threads / Recent-transcript). Optimizado para re-entrada rápida tras reset de contexto o handoff PM→especialista.
---

# Skill: Write Handoff

> Protocolo checkpoint-and-resume. Un handoff es un fichero datado que permite a una sesión fresca (o a otro agente) retomar el trabajo en marcha sin perder contexto. Optimiza la re-entrada rápida sobre el pulido.

## Cuándo usar esta skill

- Terminas una fase de trabajo (aunque no esté "completa").
- El contexto se acerca al límite de la ventana (riesgo de context rot).
- El PM va a delegar a un especialista y quiere pasarle contexto fresco curado.
- Antes de un `/clear` o de una compactación previsible.

## Dónde se escribe

`.claude/handoffs/<slug>-YYYY-MM-DD.md` — un fichero por handoff, con slug descriptivo y fecha. Commiteado a git (durable, greppable).

## Front-matter obligatorio

```yaml
---
name: <slug-descriptivo>-YYYY-MM-DD
date: YYYY-MM-DD HH:MM
project: nexus
branch: <rama-git-actual>
summary: <el punto de pivote / estado en una línea>
---
```

## Secciones de ORDEN FIJO

Escribe siempre estas secciones, en este orden:

### 1. Resume here — read this first
Lo primero que el siguiente agente debe hacer, en 1-3 bullets imperativos. "Empieza por X. El bloqueo actual es Y. No toques Z."

### 2. Goal
Qué se intenta conseguir (el objetivo de la fase), no cómo.

### 3. Key findings (this session)
Lo que se descubrió: decisiones tomadas (con sus `D-NNN` si aplica), hechos del código (`src/nexus/tools/http_probe/core.py:32`), resultados de investigación.

### 4. Gotchas
Trampas y sorpresas: timeouts inesperados, outputs de tools que cambian entre versiones, tipos que no encajan, comportamientos no obvios. Lo que te habría ahorrado tiempo saber antes.

### 5. How to test & validate
Los comandos EXACTOS para validar el estado, con el criterio de éxito. Regla Nyquist (<60s):

```bash
python -m pytest tests/ -v
python -m pytest tests/test_http_probe.py -v
python -m mypy src/nexus/
git diff --stat
```

"Pasa si: N tests en verde, sin errores de mypy."

### 6. Repo state
Estado del repo en este instante:
- Ficheros sin commitear con marca `M` (modificado) / `??` (nuevo).
- Hash del último commit + rama.
- Migraciones de schema de findings pendientes (si aplica).

### 7. Open threads / TODO
Checkboxes ordenados por prioridad. Lo que queda, lo que se difirió (con razón), y los `BLOCKED` con `{qué falló, qué se intentó, opciones}`.

```markdown
- [ ] (ALTA) Registrar nueva tool en el agente recon
- [ ] (MEDIA) Añadir tests de integración con lab Docker
- [ ] (DIFERIDO) Cache de findings — decisión de schema pendiente (D-NNN pendiente)
- [ ] (BLOCKED) Tool sqli_probe — timeout en WebGoat; investigar si el lab está levantado
```

### 8. Recent transcript (last ~10 turns)
Resumen de los últimos ~10 turnos de conversación relevantes, para que el siguiente agente entienda cómo se llegó aquí. No literal; comprimido a lo que importa.

## Plantilla completa

```markdown
---
name: http-probe-tool-2026-06-08
date: 2026-06-08 17:30
project: nexus
branch: feat/http-probe
summary: Tool http_probe implementada y verificada; falta wiring en el agente recon.
---

## Resume here — read this first
- Empieza registrando `http_probe` en `src/nexus/agents/recon.py`.
- La tool ya pasa sus tests; el bloqueo es la decisión de `approval_mode` (recon vs exploit).

## Goal
Implementar la tool http_probe siguiendo el patrón canónico y conectarla al agente de recon.

## Key findings (this session)
- Patrón core.py / tool.py / rules.py confirmado en http_probe (D-002, patrón aceptado).
- `verify=False` necesario para certs self-signed del lab; documentado en core.py.

## Gotchas
- httpx devuelve headers en minúsculas; las reglas deben usar `.lower()` para comparar.
- WebGoat en :8082 tarda >5s en responder en frío; DEFAULT_TIMEOUT=10.0 es justo.

## How to test & validate
\`\`\`bash
python -m pytest tests/test_http_probe.py -v
\`\`\`
Pasa si: 8 tests en verde.

## Repo state
- M src/nexus/tools/http_probe/core.py
- ?? tests/test_http_probe.py
- Último commit: a1b2c3d en feat/http-probe

## Open threads / TODO
- [ ] (ALTA) Wiring en src/nexus/agents/recon.py
- [ ] (MEDIA) Añadir test de integración contra Juice Shop en Docker
- [ ] (BLOCKED) approval_mode de tool.py — pendiente decisión del PM (exploit vs recon)

## Recent transcript (last ~10 turns)
PM delegó la tool http_probe → implementé core.py con httpx → añadí rules.py →
escribí tool.py con allowlist → escribí tests → verifiqué en verde → handoff aquí.
```

## Reglas
- Optimiza re-entrada rápida sobre pulido: prefiere bullets concretos a prosa.
- Pega comandos EXACTOS y criterios de éxito, no "corre los tests".
- Nunca borres handoffs antiguos: son historial.
- El handoff complementa el file-blackboard (`agent-comms.md`, `claude-progress.txt`); no lo sustituye.

## Frontera
**Nunca commit/push/tag** como parte del handoff (salvo que el PM lo pida explícitamente). Escribes el handoff y reportas; el PM integra.
