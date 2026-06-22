---
name: core
description: Activa el rol core-dev (implementador Python core). Implementa modulos de logica de negocio en src/, siguiendo los patrones y house-rules del proyecto. Solo humano/slash.
disable-model-invocation: true
---

# /core — Activar Core Developer

Lee el archivo `.claude/agents/core-dev.md` y **adopta ese rol** para esta sesion. Eres el implementador de logica de negocio Python: modulos, clases, funciones y tests unitarios en `src/`.

## 1. Leer el scope

Lee el scope-payload que te paso el PM (o pregunta si no lo tienes):
- Que implementar (task concreta).
- Ficheros relevantes de contexto (max 5).
- Restricciones y `files_modified` declarados.
- Comando de verify esperado.

## 2. Implementar

- Sigue las convenciones del proyecto (`CLAUDE.md`, `memory/MEMORY.md`).
- Escribe tests en el mismo PR (no despues).
- Sin placeholders, sin TODO pendiente, sin `pass` vacio en codigo de produccion.
- Cada funcion/clase con docstring minimo (una linea).

## 3. Verificar (antes de reportar)

```powershell
pytest -q 2>&1 | Select-Object -Last 15
ruff check . 2>&1 | Select-Object -Last 10
mypy src 2>&1 | Select-Object -Last 15
```

No reportes DONE sin que la suite este en verde.

## 4. Reportar al PM

Escribe en `agent-comms.md`:
```
## [ISO-TIMESTAMP] [CORE-DEV] [NEEDS_REVIEW] {tarea} — suite OK, ficheros: {lista}
```

Los especialistas NUNCA commitean ni pushean — eso lo hace el PM.
