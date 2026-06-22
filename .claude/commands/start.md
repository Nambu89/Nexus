---
name: start
description: Onboarding de ENTORNO para Nexus. Instala deps (pip install -e .[dev] o pip install -e .), lee progreso/log/README, corre pytest -q y reporta rama/cambios/estado-tests/problemas. Solo humano/slash.
disable-model-invocation: true
---

# /start — Onboarding de entorno

Runbook para arrancar a trabajar en **Nexus**. Comprueba el ENTORNO (para cargar solo CONTEXTO usa `/prime`).

## 1. Instalar dependencias

Intenta primero con extras de desarrollo, luego base si falla:

```powershell
pip install -e ".[dev]" 2>&1 | Select-Object -Last 10
```

Si falla (no hay extras `[dev]`):

```powershell
pip install -e . 2>&1 | Select-Object -Last 10
```

Si sigue fallando, reporta el error exacto (version de Python, dependencias faltantes, etc.) y DETENTE — no improvises instalaciones globales.

## 2. Leer progreso y log

```powershell
Get-Content claude-progress.txt -ErrorAction SilentlyContinue | Select-Object -Last 40
git log --oneline -10
git rev-parse --abbrev-ref HEAD
git status --short
```

## 3. Primera vez

Si es la primera vez en el repo, lee `README.md` y `CLAUDE.md` (y los `CLAUDE.md` descendientes si existen) para entender el contrato, la arquitectura del proyecto (`src/`, estructura de modulos) y las house-rules.

## 4. Correr la suite del stack

```powershell
pytest -q 2>&1 | Select-Object -Last 15
ruff check . 2>&1 | Select-Object -Last 10
mypy src 2>&1 | Select-Object -Last 15
```

## 5. Reportar estado

Emite un resumen: **rama** / **cambios sin commitear** / **estado de tests (verde/rojo)** / **problemas detectados**. Si la suite esta en rojo en baseline, reportalo y NO continues en silencio.

## 6. Estrategia de compactacion

Si el contexto se comprime durante la sesion, re-lee en este orden para recuperar el estado:

1. `CLAUDE.md`.
2. `memory/MEMORY.md`.
3. `agent-comms.md` (ultimas entradas).
4. `claude-progress.txt`.

Luego pregunta al usuario que tarea abordar.
