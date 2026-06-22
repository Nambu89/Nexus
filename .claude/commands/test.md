---
name: test
description: Corre la suite del stack Python (pytest -q, ruff check, mypy src), analiza fallos o actualiza claude-progress.txt al pasar. Cobertura opcional. Solo humano/slash.
disable-model-invocation: true
---

# /test — Correr la suite del stack

Runbook de testing/linting/typecheck para Nexus.

## 1. Tests + lint + typecheck

Usa la herramienta PowerShell (no Bash) para git y Python en este proyecto:

```powershell
pytest -q 2>&1 | Select-Object -Last 20
ruff check . 2>&1 | Select-Object -Last 15
mypy src 2>&1 | Select-Object -Last 20
```

Cada verificacion debe terminar en <60s (Regla Nyquist). Si una tarea no tiene check automatico, esta mal especificada.

## 2. Analizar resultados

- **En verde**: anade una linea a `claude-progress.txt` con fecha ISO y "suite OK ({N} tests passed, ruff OK, mypy OK)".
- **En rojo**: NO declares "arreglado" sin re-correr. Analiza el fallo, identifica root cause (no parches), arregla respetando las Reglas de Desviacion del proyecto, y re-corre la verificacion en ESTE mismo mensaje. Tras 2 intentos fallidos sobre el mismo problema -> reporta BLOCKED al PM.

## 3. Cobertura (opcional)

Si el usuario lo pide:

```powershell
pytest --cov=src --cov-report=term-missing -q 2>&1 | Select-Object -Last 30
```

Reporta los modulos con baja cobertura sin inventar numeros.
