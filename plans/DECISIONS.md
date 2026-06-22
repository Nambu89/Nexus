# DECISIONS.md — ADRs de Nexus

Formato: ADR-NNN. IDs únicos. Solo el PM escribe aquí.

## ADR-001 — Stack runtime LLM
**Decisión:** Microsoft Agent Framework + `agent-framework-ollama`, modelo local `qwen3:8b`
(fallback `mannix/llama3.1-8b-abliterated:tools-iq3_s`). No LangChain.
**Razón:** ya cableado y verificado (tool-calling). Zero-cloud.

## ADR-002 — Orquestación runtime
**Decisión:** `HandoffBuilder` (Triage → especialistas → Reporter). Reevaluación de PTT/LangGraph diferida a Task 2.

## ADR-003 — Persistencia
**Decisión:** SQLite + SQLAlchemy Core (`findings.db`), modelo `Finding` normalizado.

## ADR-004 — Lab aislado
**Decisión:** targets Docker bind-only `127.0.0.1`, datos sintéticos. **Solo test/preprod.** Ningún target de producción ni usuarios reales.

## ADR-005 — Sistema dev
**Decisión:** hooks en Python (no Node), gates fail-closed, PM como único interfaz humano.

## ADR-006 — Plugin ponytail
**Decisión:** habilitar `ponytail` (minimalismo/YAGNI) vía marketplace `Nambu89/ponytail` (idéntico al oficial `DietrichGebert/ponytail`).

## ADR-007 — Taxonomía de gates
**Decisión:** adoptar el modelo de 4 gates de gsd-core (pre-flight / revision+stall / escalation / abort). gsd-core y WWP = implementaciones de referencia; se reutilizan patrones, no código (Node/TS).

## ADR-008 — graphify como referencia de Task 2
**Decisión:** `graphify` (NetworkX knowledge-graph) marcado como referencia para Task 2 (backend Ollama, MCP graph-query server, store DiGraph+JSON+union-merge, analítica attack-graph, taxonomía confianza EXTRACTED/INFERRED/AMBIGUOUS). No se integra en Task 1.

## ADR-009 — Safety policy-gateway en código (Task 2, slice 1)
**Decisión:** las líneas rojas de pentest (scope allowlist default-deny con resolución DNS, datos mock, bind 127.0.0.1, HITL para acciones intrusivas, audit trail) se refuerzan en CÓDIGO vía `src/nexus/safety/` — un decorador `@guard(risk=...)` que envuelve cada `@tool` y corre una pipeline pre-acción (kill-switch → scope → policy/HITL → audit JSONL). HITL (prompt CLI) solo para `Risk.EXPLOIT`; recon/active autónomos. El módulo de implementación se llama `gateway.py` (no `guard.py`) para no colisionar con el export público `guard`. Design: `docs/design/2026-06-22-safety-policy-gateway.md` (D-001..D-008).
