# CLAUDE.md — Nexus

## Qué es Nexus
Plataforma de **adversary emulation / pentesting** orquestada por agentes LLM locales vía
**Ollama** (Microsoft Agent Framework + `agent-framework-ollama`, `qwen3:8b`). Pruebas **solo
contra entornos de test/preproducción con datos mockeados o falsos**, lab Docker en `127.0.0.1`.

## DOS subsistemas multiagénticos (no confundir)
- **Sistema dev (este `.claude/`):** agentes Claude Code que *construyen* Nexus (PM + especialistas + gates).
- **Sistema runtime (en `src/nexus/`):** agentes LLM que *hacen* pentest (Triage/Web/Creds/Network/Reporter).

## PM = único interfaz humano
El usuario habla **solo** con `pm-coordinator`. El PM carga el blackboard completo, orquesta a
los especialistas en contexto fresco (`Task`), es dueño de los gates y la única frontera de
commit/push. Ningún especialista habla con el usuario.

## Ciclo RPI (fail-closed)
Research+Design (system-architect) → Plan (PM) → **CHECK** (plan-checker=PASS) → aprobación
humana → Implement (especialistas en waves) → **VERIFY** (verifier=VERIFIED) → QA opcional → commit.
Gates fail-closed (taxonomía 4 tipos: pre-flight / revision+stall / escalation / abort).

## Ponytail escalera (todo agente que produce código)
1) ¿Necesita existir? (YAGNI) 2) ¿stdlib? 3) ¿feature nativa? 4) ¿dep ya instalada? 5) ¿una
línea? 6) solo entonces, código mínimo. Marcar simplificaciones con `# ponytail: {techo + upgrade-path}`.
Nunca simplificar: validación en trust-boundaries, seguridad, manejo de errores que evita pérdida de datos.

## LÍNEAS ROJAS (pentest)
- **Solo test/preproducción.** Ningún target de producción ni de usuarios reales.
- **Datos mock/falsos** siempre.
- Targets del lab bind-only `127.0.0.1` (Juice Shop/DVWA/WebGoat/DVNA).
- Exploits/acciones intrusivas requieren **HITL** (aprobación humana vía PM).

## Stack
Python 3.12 · Microsoft Agent Framework + agent-framework-ollama · Typer CLI · Rich UI ·
SQLAlchemy Core + SQLite (`findings.db`) · pytest/ruff/mypy.

## Blackboard (versionado en git)
`CLAUDE.md` · `plans/DECISIONS.md` (ADR, solo PM) · `plans/ROADMAP.md` · `memory/MEMORY.md` (+feedback_*) ·
`agent-comms.md` (append-only) · `claude-progress.txt`.

## Verificación
`pytest -q && ruff check . && mypy src` (debe terminar <60s).
