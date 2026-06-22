---
name: tool-and-guard-pattern
description: Patrón @tool/@guard de Nexus y la frontera del safety-gateway — qué se gatea y qué no
metadata:
  type: project
---

Las tools de Nexus se registran con `@tool(approval_mode="never_require")` de `agent_framework` y devuelven SIEMPRE un JSON-string (`json.dumps(payload, ensure_ascii=False)`), nunca propagan excepción al LLM (try/except → JSON con `error`). Ejemplo de lectura DB pura: `src/nexus/tools/meta/findings_query.py`.

El `@guard(risk=Risk.ACTIVE|EXPLOIT)` (de `nexus.safety`) se pone **debajo** de `@tool` y SOLO en tools que hacen **acciones de red intrusivas contra un target** (ej. `src/nexus/tools/sqli_probe/tool.py`). El gateway valida scope (allowlist `127.0.0.1`), HITL para exploits y kill-switch, y escribe el audit JSONL.

**Why:** Distinguir "acción contra un target" de "operación local" es la línea que decide si una tool lleva `@guard`. Generar un reporte local desde la DB (slice reporting, `report_markdown`/`report_html`) NO es acción de red contra un target → va `@tool` sin `@guard`; ponerle guard sería un falso positivo (no hay target que validar). Esto se decidió explícitamente en `docs/design/2026-06-22-reporting-owasp.md` (D-006).

**How to apply:** Al diseñar una tool nueva, pregúntate: ¿envía paquetes/cambia estado en un sistema externo? Sí → `@guard` con el Risk adecuado. No (lee DB, escribe fichero local, computa) → `@tool` sin `@guard`, y **declara el motivo explícitamente** en el design-doc. El audit log (`CONFIG.audit_path` = `./audit.log`, JSONL) registra `tool/target/risk/decision/reason` por decisión del gateway; NO guarda `finding.id`, así que no se puede correlacionar audit con findings por id.
