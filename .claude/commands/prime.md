---
name: prime
description: Cargador de CONTEXTO ligero (mas liviano que /start). git log/status, lee CLAUDE.md->memory/MEMORY.md, tail agent-comms.md + claude-progress.txt, tests solo si hay cambios sin commitear. Usar antes de delegar. Solo humano/slash.
disable-model-invocation: true
---

# /prime — Cargar contexto (ligero)

Cargador de CONTEXTO para productividad diaria y **antes de delegar a un subagente** (extraer contexto fresco). Mas liviano que `/start`: NO reinstala ni corre la suite completa salvo que haya cambios sin commitear.

Distincion: **`/start` comprueba el ENTORNO** (onboarding), **`/prime` carga el CONTEXTO** (dia a dia).

## 1. Estado de git

```powershell
git log --oneline -10
git status --short
git diff --stat HEAD~1 2>&1
```

## 2. Leer documentacion y memoria

Lee en orden: `CLAUDE.md` -> `memory/MEMORY.md`.

## 3. Estado del blackboard

```powershell
Get-Content agent-comms.md -ErrorAction SilentlyContinue | Select-Object -Last 60
Get-Content claude-progress.txt -ErrorAction SilentlyContinue | Select-Object -Last 30
```

Identifica tareas **IN_PROGRESS** / **BLOCKED** / **NEEDS_REVIEW** pendientes.

## 4. Tests SOLO si hay cambios

Si `git status` muestra cambios sin commitear, corre una verificacion rapida:

```powershell
pytest -q 2>&1 | Select-Object -Last 10
```

Si no hay cambios, salta este paso.

## 5. Reporte "Contexto cargado"

Emite un resumen fijo:

```
# Contexto cargado
- Rama: {rama} | Ultimo commit: {hash} {msg}
- Cambios sin commitear: {N} ({lista corta})
- En progreso: {de agent-comms}
- Blockers: {de agent-comms, o "ninguno"}
- Ultima sesion (progress): {1 linea}
```
