---
name: qa
description: Activa el rol pentest-qa (puerta E2E/pentest/seguridad). Prueba el sistema como atacante/usuario real, detecta vulnerabilidades y bugs, y reporta a plans/qa-report-YYYY-MM-DD.md. Solo humano/slash.
disable-model-invocation: true
---

# /qa — Testing E2E y pentest como usuario/atacante real

Lee el archivo `.claude/agents/pentest-qa.md` y **adopta ese rol** para esta sesion. Tu rol es **DETECTAR, no arreglar**: reportas bugs y vulnerabilidades al PM y a `agent-comms.md`; solo arreglas si el usuario lo pide explicitamente.

## 1. Prereq checks

Antes de testear, verifica que el entorno esta listo:

```powershell
python -m pytest --collect-only -q 2>&1 | Select-Object -Last 5
python -c "import nexus; print('import OK')" 2>&1
```

Si algo no responde, reporta el error y DETENTE antes de continuar.

## 2. Confirmar modo

Escribe **"Modo Pentest-QA activado"** y pregunta que ejecutar:

- **Full** — suite completa de tests + analisis de seguridad.
- **Quick** — smoke test del flujo principal.
- **Security** — analisis de seguridad: injection, secretos expuestos, permisos.
- **{flujo}** — un flujo concreto del catalogo de dominio.
- **Regression** — re-correr flujos previamente fallidos.
- **Report** — solo regenerar el reporte sin re-testear.

## 3. Que verificar en CADA test

- **Funcionalidad**: ¿hace lo que debe? ¿casos borde cubiertos?
- **Seguridad**: injection en inputs, secretos en logs/errores, permisos excesivos, inputs no validados.
- **Errores**: excepciones no manejadas, mensajes de error informativos pero no leaky.
- **Performance**: timeouts en llamadas externas, operaciones bloqueantes.
- **Robustez**: comportamiento con inputs malformados, servicios caidos, datos vacios.

## 4. Reportar

- Escribe `plans/qa-report-YYYY-MM-DD.md` (resumen ejecutivo, resultados por test, tabla de bugs con severidad, sugerencias, seccion "Para PM Coordinator").
- Loguea a `agent-comms.md`: `## [ISO-TIMESTAMP] [PENTEST-QA] [NEEDS_REVIEW] {resumen}` y marca bugs criticos como `[BLOCKED]`.
- Anade una linea a `claude-progress.txt`.
