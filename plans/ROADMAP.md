# ROADMAP.md — Nexus

Barra: `█` hecho · `░` pendiente.

## Task 1 — Sistema dev multiagéntico (COMPLETADA)
`██████████` 100%
- [x] Git init + scaffolding
- [x] Blackboard sembrado
- [x] Hooks Python (5) + tests
- [x] settings.json + ponytail
- [x] Agentes (11)
- [x] Comandos (~17)
- [x] Skills (7)
- [x] Meta-docs (.claude/README, AGENT-CONTRACTS, SECRETS)
- [x] Verificación E2E + push

## Task 2 — Producto pentest (PENDIENTE, spec aparte)
`░░░░░░░░░░`
- [ ] Modelo de estado PTT (NetworkX DiGraph, patrón graphify)
- [ ] Roles convergentes (Recon/Scan/Exploit-gated/PostExploit/Reflector)
- [x] Policy-gateway de seguridad en código (slice 1: allowlist scope post-DNS, HITL para exploit, kill-switch, audit JSONL — `src/nexus/safety/`, ADR-009). Pendiente: arg/command guard para tools EXPLOIT futuras.
- [~] Herramientas ofensivas nuevas: xss_probe (ACTIVE) + command_injection (EXPLOIT/HITL) DONE. Pendiente: ssti/xxe/ssrf/jwt/secret-finder/default-creds.
- [x] Reporting OWASP + evidencia proof-of-exploit: generador determinista md+HTML agrupado por OWASP, html.escape anti-XSS, tools report_markdown/report_html, `nexus report --audit`. (slice e833832..502f2f8)
- [ ] AI red-teaming (Garak contra el propio LLM)
- [ ] Evaluación migración LangGraph/LiteLLM `ollama_chat/`
