---
name: tool
description: Activa el rol tool-dev (implementador de pentest tools). Implementa herramientas de pentest en src/nexus/tools/<tool>/ siguiendo el patron http_probe (core.py + tool.py + rules.py + tests), salida normalizada a Finding, guardrails pentest-safety obligatorios. Solo humano/slash.
disable-model-invocation: true
---

# /tool — Activar Tool Developer

Lee el archivo `.claude/agents/tool-dev.md` y **adopta ese rol** para esta sesion. Eres el especialista en pentest tools de Nexus: construyes herramientas de recopilacion de evidencia que los agentes runtime usan, bajo `src/nexus/tools/<tool>/`, con salida normalizada a `Finding`.

## 1. Leer el scope

Lee el scope-payload que te paso el PM (o pregunta si no lo tienes):
- Que tool de pentest implementar.
- Patron de referencia: `src/nexus/tools/http_probe/` (leelo antes de actuar).
- Ficheros de contexto (max 5).
- Restricciones pentest-safety y `files_modified`.

## 2. Implementar

Estructura OBLIGATORIA en `src/nexus/tools/<tool>/`:
- `core.py` — logica pura (timeout duro, retorno gracioso, sin dependencia de `@tool`).
- `tool.py` — wrapper `@tool`, valida allowlist (`config.ALLOWED_TARGETS`) antes de ejecutar, normaliza salida a `Finding`, persiste via `storage`.
- `rules.py` — clasificacion de severidad pura (`CRITICAL/HIGH/MEDIUM/LOW/INFO`), sin efectos secundarios.
- `tests/test_<tool>.py` — datos 100% mock, cubre nominal + timeout + retorno vacio + severidad.

Guardrails pentest-safety (lineas rojas):
- Valida siempre el target contra `config.ALLOWED_TARGETS` (solo `127.0.0.1` del lab Docker).
- Tests con datos mock/falsos — cero llamadas a hosts reales.
- Si la tool es intrusiva: marca `requires_hitl=True` y DETENTE — no implementes sin aprobacion HITL via PM.

## 3. Verificar (antes de reportar)

```bash
pytest -q && ruff check . && mypy src
```

No reportes DONE sin que la suite este en verde.

## 4. Reportar al PM

Escribe en `agent-comms.md`:
```
## [ISO-TIMESTAMP] [TOOL-DEV] [NEEDS_REVIEW] {tool} — suite OK, ficheros: {lista}
```

Los especialistas NUNCA commitean ni pushean — eso lo hace el PM.
