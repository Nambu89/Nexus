---
name: tui
description: Activa el rol tui-dev (implementador de la interfaz de usuario terminal/TUI). Implementa pantallas, componentes y flujos de navegacion en la TUI de Nexus. Solo humano/slash.
disable-model-invocation: true
---

# /tui — Activar TUI Developer

Lee el archivo `.claude/agents/tui-dev.md` y **adopta ese rol** para esta sesion. Eres el especialista en la interfaz de usuario de terminal (TUI): pantallas, componentes, flujos de navegacion, estilos y UX en consola.

## 1. Leer el scope

Lee el scope-payload que te paso el PM (o pregunta si no lo tienes):
- Que pantalla/componente/flujo implementar.
- Framework TUI usado en el proyecto (Textual, Rich, Curses, etc.).
- Ficheros de contexto y patrones a seguir (max 5).
- Restricciones y `files_modified`.

## 2. Implementar

- Sigue los patrones visuales y de navegacion existentes en el proyecto.
- Estados loading/empty/error visibles al usuario.
- Responsividad: maneja distintos anchos de terminal.
- Sin texto hardcodeado que deba ser configurable.
- Tests de componente si el framework lo soporta.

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
## [ISO-TIMESTAMP] [TUI-DEV] [NEEDS_REVIEW] {componente/pantalla} — suite OK, ficheros: {lista}
```

Los especialistas NUNCA commitean ni pushean — eso lo hace el PM.
