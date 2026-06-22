---
name: design-doc-conventions
description: Convenciones reales de los design-docs de Nexus en docs/design/ — front-matter, secciones fijas, token-table
metadata:
  type: project
---

Los design-docs de Nexus viven en `docs/design/YYYY-MM-DD-<topic>.md` y siguen un formato consistente observado en los docs existentes (`2026-06-22-safety-policy-gateway.md`, `2026-06-22-offensive-tools-xss-cmdi.md`).

Front-matter YAML: `version` (p. ej. `alpha`), `name` (kebab del topic), `description` (un párrafo denso), `status` (`draft`), `date`, `owner` (`system-architect`).

Secciones en orden fijo: Overview > Goals > Non-Goals (>=1) > Context/Constraints > Decisions (`### D-NNN`) > Interfaces / Data Contracts > Do's and Don'ts > Risks > Iteration Guide > Known Gaps. Cierre con `## PLANNING COMPLETE` o `## ESCALATE`.

**Why:** El RPI consume estos docs; el plan-checker y el implementador esperan ese esqueleto exacto.

**How to apply:** Al escribir un design-doc nuevo, copia este esqueleto. Define **toda** referencia `{namespace.key}` en una **tabla de tokens** dentro de la sección Context (los docs existentes ponen `module.*/ref.*/pattern.*/redline.*` en la tabla) o en un anchor inline (`# {iface.x}` en bloques de código, `### D-NNN` para `{decision.dNNN}`). Regla dura: ningún `{token}` colgante. El bash_gate del repo bloquea `python`/`import` en la Bash tool (default-deny allow-list), así que valida tokens/secciones con Grep, no con scripts python.
