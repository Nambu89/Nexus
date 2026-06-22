---
version: alpha
name: reporting-owasp
description: Diseño del slice de Reporting (Task 2) — un generador de reportes determinista (NO-LLM) que lee findings de la DB y produce un reporte agrupado por OWASP Top 10 en markdown Y HTML, con paquetes de evidencia proof-of-exploit por finding. Núcleo puro nuevo (src/nexus/reporting/generator.py) con build_markdown_report / build_html_report (sin DB/red/LLM); HTML self-contained con CSS inline y html.escape de todo string derivado de finding (anti-inyección, los findings llevan payloads/respuestas controladas por atacante); extensión de writer.py para escribir .html; dos @tool (report_markdown / report_html, approval_mode never_require, SIN @guard — generar un reporte local de la DB no es una acción de red contra un target); cableado en el ReportAgent; comando CLI `nexus report` con flag opcional --audit (apéndice del audit-trail JSONL como lista plana). Cierra el loop del pentest (recon→exploit→report).
status: draft
date: 2026-06-22
owner: system-architect
---

# Reporting Slice — Generador determinista OWASP-grouped (markdown + HTML) con proof-of-exploit

## Overview

Nexus ya recolecta findings (recon + tools ofensivas) y los persiste en SQLite, pero el "reporte" actual es texto libre que el LLM del ReportAgent improvisa a partir del listado — no determinista, no reproducible, sin estructura. Este slice cierra el loop del pentest (recon→exploit→**report**) con un **generador determinista (NO-LLM)** que lee findings de la DB y emite un reporte **agrupado por OWASP Top 10** en dos formatos: **markdown** (para diffs/Git/lectura plana) y **HTML** self-contained (para compartir/abrir en navegador). Cada finding se renderiza como un **paquete de evidencia proof-of-exploit**: título, severidad, target, descripción, `evidence` (payload+respuesta — la prueba), remediación, refs OWASP, timestamp, y opcionalmente el `raw_output`.

El corazón es un módulo **puro** nuevo, `{module.generator}`, con dos funciones de misma firma (`{iface.build_md}` / `{iface.build_html}`) que NO tocan DB, red ni LLM — son testeables con una `list[Finding]` fabricada a mano y deterministas dado el mismo input. Encima se cablean: (1) la extensión de `{module.writer}` para escribir `.html` además de `.md`; (2) dos tools `{iface.tool_md}` / `{iface.tool_html}` bajo `{pattern.report_tools}` que cargan findings, llaman al generador y escriben a disco, devolviendo JSON-string con `path/count/by_severity/by_owasp`; (3) el cableado en el `{ref.report_agent}` para que use los renderers en vez de texto libre; (4) el comando `{iface.cli_report}` (`nexus report`) con flag `--audit` que adjunta un apéndice del audit-trail (`{module.audit_reader}`) como prueba de que los exploits intrusivos pasaron HITL.

El principio rector es **determinismo**: mismo set de findings → byte-idéntico reporte (módulo el `generated_at` que el caller inyecta). Eso lo hace auditable, testeable y reproducible — lo contrario al texto LLM. La segunda red de seguridad es **anti-inyección**: los findings contienen payloads y respuestas controladas por el atacante (XSS, SQLi, command injection), así que **todo** string derivado de finding se pasa por `html.escape` antes de interpolarse en el HTML (ver `{decision.d004}`).

## Goals

- Crear el módulo puro `{module.generator}` con `{iface.build_md}` y `{iface.build_html}` (misma firma), sin DB/red/LLM, deterministas dado el input (ver `{decision.d001}`).
- Agrupar findings por OWASP usando `finding.owasp_ref`, primer ref para determinismo, findings sin ref → `{group.otros}`; orden interno por `{finding.severity_order}`; cabecera = resumen ejecutivo (total + counts por severidad + counts por grupo OWASP) (ver `{decision.d002}`).
- Renderizar cada finding como **paquete de evidencia proof-of-exploit**: título, severidad, target, descripción, `evidence`, remediación, `owasp_ref`, timestamp; `raw_output` opcional (ver `{decision.d003}`).
- HTML **self-contained**: template string con CSS inline, **sin dependencias nuevas**; `html.escape` de todo string derivado de finding; severidad → clase/color CSS (ver `{decision.d004}`).
- Extender `{module.writer}` para escribir `.html` además de `.md`, reutilizando `build_report_filename` con extensión configurable, manteniendo backward-compat con los callers actuales (ver `{decision.d005}`).
- Crear `{pattern.report_tools}` con `{iface.tool_md}` y `{iface.tool_html}` (`@tool(approval_mode="never_require")`, **sin `@guard`**): cargan findings vía `list_all(make_engine())`, llaman al generador, escriben vía writer, devuelven JSON `{"path","count","by_severity","by_owasp"}` (ver `{decision.d006}`).
- Cablear `{iface.tool_md}` + `{iface.tool_html}` en `{ref.report_agent}` (`tools=[...]`) y actualizar sus INSTRUCTIONS para que use los renderers, no texto libre (ver `{decision.d007}`).
- Añadir el comando `{iface.cli_report}` (`nexus report`) en `{ref.cli}`: carga findings, genera md+html en `./reports/`, imprime los paths; flag opcional `--audit` → adjunta apéndice del audit-trail (ver `{decision.d008}`).
- Helper mínimo `{module.audit_reader}` (`read_audit(path) -> list[dict]`) que tolera fichero ausente (`{redline.audit_path}` no existe aún → `[]`).
- Tests deterministas del generador con `list[Finding]` fabricada (sin DB), incluyendo casos de inyección (payload con `<script>` → escapado en HTML) y casos sin `owasp_ref`.

## Non-Goals

- **NO** PDF ni ningún formato más allá de markdown + HTML en este slice (extensible en v2; el writer extensible deja la puerta abierta).
- **NO** prosa generada por LLM en el camino determinista: el generador es 100% Python puro; el ReportAgent **invoca** los renderers, no redacta el cuerpo (ver `{decision.d007}`). El LLM puede añadir una nota de portada vía su texto de salida, pero el reporte persistido lo produce el generador.
- **NO** dependencias nuevas: HTML self-contained con string template + CSS inline, sin Jinja2/markdown2/weasyprint (ver `{decision.d004}`).
- **NO** cambios al gateway de safety (`src/nexus/safety/`), al schema de findings (`src/nexus/models/finding.py`, `src/nexus/storage/schema.py`) ni a la API de repo (`src/nexus/storage/repo.py`): este slice los **consume** tal cual.
- **NO** correlación audit↔finding por id: el audit log (`{module.audit_reader}`) NO comparte clave con los findings (registra `tool/target/risk/decision`, no `finding.id`). El apéndice `--audit` es una **lista plana** cronológica, no un join (ver `{decision.d008}`).
- **NO** mutación de findings ni escritura a la DB: el reporting es read-only sobre la DB + write-only sobre `./reports/` y stdout.
- **NO** filtrado/parametrización avanzada del set de findings en este slice (sin `--severity`, `--target`, rango de fechas en `nexus report`): se reporta **todo** (`list_all`). Filtros quedan para v2.
- **NO** un mapeo/normalización de strings OWASP arbitrarios a categorías canónicas: se agrupa por el valor literal de `owasp_ref[0]` tal cual viene en la DB (extensible en v2).

## Context / Constraints

Estado actual del repo (mapa verificado, `file:line`) y tokens canónicos. **Toda referencia `{...}` del doc resuelve en esta tabla.**

| Token | Valor / Significado |
|---|---|
| `{module.writer}` | `src/nexus/reporting/writer.py` — EXISTE, puro. `write_report(markdown, *, target, reports_dir=Path("./reports"), now=None) -> Path` (escribe `.md` a `./reports/<ts>-<slug>.md`, normaliza newline final, `mkdir parents=True`); `build_report_filename(target, *, now=None) -> str` (Windows-safe, ext `.md` hardcodeada en `name = f"{ts}-{slug}.md"`, writer.py:115); helpers `_slug_target`, `_format_timestamp`, `_WINDOWS_UNSAFE_RE`. Este slice lo EXTIENDE (extensión configurable). |
| `{module.generator}` | `src/nexus/reporting/generator.py` — **NUEVO**, módulo puro. Contiene `{iface.build_md}`, `{iface.build_html}`, y helpers puros (`{helper.group_by_owasp}`, `{helper.sort_by_severity}`, `{helper.summary}`, `{helper.severity_class}`). Sin imports de `nexus.storage`, `httpx`, ni `agent_framework`. |
| `{module.audit_reader}` | `read_audit(path: Path) -> list[dict]` — **NUEVO**, helper mínimo. Lee el JSONL de `{redline.audit_path}` línea a línea (`json.loads` por línea, salta líneas vacías/corruptas best-effort), tolera fichero ausente → `[]`. Ubicación propuesta: dentro de `{module.generator}` o un `src/nexus/reporting/audit_reader.py` hermano (decisión de ubicación en `{decision.d008}`). |
| `{model.finding}` | `nexus.models.finding.Finding` (finding.py:58) — dataclass: `tool, category, severity(Literal critical/high/medium/low/info), title, description, target, id(uuid4), cvss(float|None), evidence(str), owasp_ref(list[str]), remediation(str), timestamp(datetime UTC tz-aware), raw_output(dict)`; `__post_init__` normaliza `target`; `to_dict()` serializa JSON-friendly y **omite `raw_output`**. |
| `{finding.severity_order}` | `('critical','high','medium','low','info')` — rank descendente. El orden interno de cada grupo OWASP. Mirror del `SEVERITY_ORDER` de `nexus.ui.common` (no se importa; el generador define el suyo para no acoplar a la UI). |
| `{repo.list_all}` | `nexus.storage.repo.list_all(engine) -> list[Finding]` (repo.py:72) — todos los findings, más reciente primero. Importable como `from nexus.storage import list_all, make_engine`. Es la única lectura que usan las tools y el CLI. |
| `{ref.report_agent}` | `src/nexus/agents/reporter.py` — SKELETON. `build_report_agent(model=None) -> Agent`; hoy `tools=[findings_query]`; INSTRUCTIONS dicen que `report_markdown`/`report_html` están "próximamente" (reporter.py:30-31). Es el agente terminal (sin handoffs salientes). Este slice añade las 2 tools y reescribe las INSTRUCTIONS. |
| `{ref.cli}` | `src/nexus/__main__.py` — Typer app. Tiene `version/config/hello/smoke-models/recon/pentest` + subgrupo `findings_app` (`list`/`clear`). Ya importa `from nexus.reporting import write_report` y `from nexus.storage import list_all, make_engine`. El nuevo `report` es un `@app.command()`. |
| `{ref.findings_query}` | `src/nexus/tools/meta/findings_query.py` — la tool existente más cercana en forma: `@tool(approval_mode="never_require")`, lee de la DB (`list_findings`), **sin `@guard`**, devuelve JSON-string (`json.dumps(..., ensure_ascii=False)`), envuelve la lectura en try/except devolviendo `count:0 + error` en vez de propagar. El espejo a calcar para `{pattern.report_tools}`. |
| `{ref.sqli_probe}` | `src/nexus/tools/sqli_probe/tool.py` — tool de red: `@tool(approval_mode="never_require")` + `@guard(risk=Risk.ACTIVE)`. **Contraste deliberado**: las report tools NO llevan `@guard` porque no son acciones de red contra un target (ver `{decision.d006}`). |
| `{pattern.report_tools}` | Nuevo paquete `src/nexus/tools/report/` (`__init__.py` + `report_markdown.py` + `report_html.py`, o un único `tool.py` con ambas). Patrón: `@tool(approval_mode="never_require")`, **sin `@guard`**, lee `{repo.list_all}`, llama al generador, escribe vía `{module.writer}`, devuelve JSON-string. Try/except best-effort como `{ref.findings_query}`. |
| `{redline.audit_path}` | `CONFIG.audit_path` = `Path(os.getenv("NEXUS_AUDIT_PATH", "./audit.log"))` (config.py:55). JSONL append-only escrito por `nexus.safety.audit.record`: una línea `{timestamp, tool, target_raw, target_resolved, risk, decision, reason}` por decisión del gateway. Puede no existir (ningún exploit lanzado aún). |
| `{redline.db_path}` | `CONFIG.db_path` = `Path("./findings.db")` (config.py:44). La DB que `make_engine()` abre. |
| `{redline.reports_dir}` | `./reports` — carpeta destino por defecto de `{module.writer}`, relativa al cwd. Se crea con `mkdir(parents=True, exist_ok=True)`. |
| `{group.otros}` | `"Otros / Sin categoría"` — grupo donde caen los findings con `owasp_ref` vacío. Aparece **siempre el último** en el orden de grupos. |
| `{owasp.order}` | Orden determinista de grupos OWASP: por el código del ref ascendente lexicográfico (`A01:2021` < `A02:2021` < ... < `A10:2021`), con `{group.otros}` al final. Garantiza output reproducible aunque la DB devuelva findings en cualquier orden. |
| `{redline.lab}` | Líneas rojas pentest no negociables: solo lab Docker `127.0.0.1`, datos mock, HITL para exploits intrusivos. El reporting es read-only/local y no las toca, pero el apéndice `--audit` es **prueba** de que el HITL se aplicó. |
| `{pattern.json_return}` | Convención de retorno de las tools de Nexus: `json.dumps(payload, ensure_ascii=False)` como `str`; nunca propagar excepción al LLM (envolver en try/except → JSON con `error`). |

Decisiones bloqueadas heredadas (no negociables): el schema de `{model.finding}`, la API de `{module.writer}` actual (backward-compat), y `{redline.lab}`.

## Decisions

### D-001 — Módulo puro `generator.py` con dos renderers de misma firma
`{decision.d001}` Crear `{module.generator}` con `{iface.build_md}` y `{iface.build_html}`, ambas de firma idéntica: `(findings: list[Finding], *, target: str | None = None, generated_at: datetime | None = None, audit: list[dict] | None = None) -> str`. **Puro**: sin DB, red ni LLM. **Razón**: separar el "qué se renderiza" (puro, determinista, testeable con findings fabricados) del "de dónde vienen los findings y a dónde van" (tools/CLI, con I/O). Misma firma → simetría md/html, un único contrato mental. Sobre `generated_at`: las funciones puras **aceptan `None` y NO llaman `datetime.now` internamente** en el camino testeado — el caller (tool/CLI) inyecta el timestamp; si llega `None` el render omite la línea "generado el" o usa un placeholder estable, nunca un valor no-determinista que rompa los tests. **Trade-off**: dos funciones casi gemelas comparten helpers (`{helper.summary}`, `{helper.group_by_owasp}`) pero divergen en el formato — se acepta duplicación mínima de estructura a cambio de claridad.

### D-002 — Agrupación por OWASP (primer ref), orden determinista, cabecera = resumen ejecutivo
`{decision.d002}` Agrupar por `finding.owasp_ref`: un finding con varios refs se coloca bajo **su primer ref** (`owasp_ref[0]`) — determinista y sin duplicar el finding en varios grupos. Findings con `owasp_ref` vacío → `{group.otros}`. Los grupos se ordenan por `{owasp.order}`; dentro de cada grupo, por `{finding.severity_order}` (critical→info), y a igualdad de severidad por `timestamp` ascendente (desempate estable). La **cabecera** es un resumen ejecutivo: total de findings + counts por severidad + counts por grupo OWASP. **Razón**: el primer ref evita ambigüedad y doble conteo; un orden total explícito hace el output byte-reproducible aunque `list_all` devuelva en orden de timestamp; el resumen ejecutivo da contexto de un vistazo (lo que un lector de seguridad espera arriba del todo). **Trade-off**: un finding multi-ref solo aparece bajo uno; se documenta como Known Gap (cross-reference en v2).

### D-003 — Paquete de evidencia proof-of-exploit por finding
`{decision.d003}` Cada finding se renderiza con: `title`, `severity`, `target`, `description`, `evidence` (payload+respuesta — la prueba del exploit), `remediation`, `owasp_ref`, `timestamp`. `raw_output` es **opcional**: en HTML va en un `<details>` colapsado (`{decision.d004}` lo escapa); en markdown va en un bloque fenced (```` ``` ````) o se omite si está vacío. **Razón**: el `evidence` es el núcleo "proof-of-exploit" que justifica el finding (sin él, el reporte es una lista de afirmaciones); el `raw_output` puede ser voluminoso/ruidoso, por eso colapsado/opcional. **Trade-off**: incluir evidencia cruda aumenta el tamaño del reporte y el riesgo de inyección — mitigado por `html.escape` (`{decision.d004}`).

### D-004 — HTML self-contained, sin deps, con `html.escape` de todo string de finding
`{decision.d004}` `{iface.build_html}` devuelve un **string HTML autónomo**: un template con `<style>` inline (CSS embebido), **sin dependencias nuevas** (mirror de la idea self-contained de graphify). **Todo** string derivado de finding (`title`, `description`, `evidence`, `remediation`, `target`, `owasp_ref`, `raw_output` serializado) se pasa por `html.escape(...)` **antes** de interpolarse. La severidad mapea a una clase/color CSS vía `{helper.severity_class}` (p. ej. `critical→#b00020`, `high→#d35400`, ...). **Razón**: los findings contienen payloads y respuestas **controladas por el atacante** (XSS `<script>`, SQLi, command injection) — interpolarlos sin escapar convertiría el reporte en un vector de XSS contra quien lo abra. Self-contained = un solo `.html` que se abre/comparte sin assets externos ni CSP que pelear. **Trade-off**: CSS inline es menos mantenible que un `.css` externo; se acepta por portabilidad y zero-deps. La severidad/los nombres de grupo/los headers **no** se escapan (son valores controlados por nosotros, del `Literal` Severity), solo lo derivado de finding.

### D-005 — Extender `writer.py` para escribir `.html` (extensión configurable, backward-compat)
`{decision.d005}` Extender `{module.writer}` para soportar `.html` además de `.md`. Opción elegida: **parámetro de extensión configurable** en `build_report_filename` (`ext: str = "md"`) + un sibling `write_report_html(html, *, target, reports_dir=Path("./reports"), now=None) -> Path` (o `write_report(..., ext="md")`). Se reutiliza `build_report_filename(target, *, now=None, ext="md")` cambiando solo `name = f"{ts}-{slug}.{ext}"` y el saneo Windows-safe se mantiene. **Backward-compat dura**: `write_report(markdown, *, target, reports_dir, now)` conserva su firma y default `.md` — los callers actuales (`{ref.cli}` pentest, reporter) no cambian. **Razón**: una sola pieza de lógica de naming (Windows-safe, slug, timestamp) sirve para ambos formatos; un sibling explícito `write_report_html` es más legible que sobrecargar semánticamente `write_report`. **Trade-off**: dos funciones de escritura casi idénticas — se acepta; comparten `build_report_filename`.

### D-006 — Tools `report_markdown` / `report_html`: `@tool` SIN `@guard`
`{decision.d006}` Crear `{pattern.report_tools}` con `{iface.tool_md}` y `{iface.tool_html}`, ambas `@tool(approval_mode="never_require")` y **explícitamente sin `@guard`**. Cada una: carga findings vía `list_all(make_engine())`, llama al generador correspondiente (inyectando `generated_at=datetime.now(timezone.utc)`), escribe vía `{module.writer}`, devuelve `{pattern.json_return}` con `{"path","count","by_severity","by_owasp"}`. Try/except best-effort (mirror `{ref.findings_query}`): si la DB no existe → `count:0 + error`. **Razón del no-`@guard`** (declarada explícitamente): el safety gateway (`@guard`) existe para gatear **acciones de red intrusivas contra un target** (scope allowlist `127.0.0.1`, HITL para exploits, kill-switch). Generar un reporte **local** a partir de findings **ya** en la DB **no es una acción de red contra un target** — no envía paquetes, no toca el lab, no es state-changing sobre ningún sistema externo. Aplicar `@guard` aquí sería un falso positivo conceptual (no hay `target` que validar contra el allowlist) y añadiría fricción HITL a una operación inocua. **Trade-off**: el escritor de fichero es I/O local sin gate — aceptable: escribe solo bajo `./reports/` con nombre Windows-safe derivado del target, sin path traversal (slug saneado).

### D-007 — Cablear las tools en el ReportAgent y reescribir sus INSTRUCTIONS
`{decision.d007}` Añadir `{iface.tool_md}` + `{iface.tool_html}` a `tools=[...]` del `{ref.report_agent}` (junto a `findings_query`) y reescribir las INSTRUCTIONS: el agente debe **invocar los renderers** para producir el reporte persistido, no redactar el cuerpo a mano. Las INSTRUCTIONS dejan de decir "próximamente" y pasan a: (1) consultar findings, (2) llamar `report_markdown` y `report_html`, (3) reportar al usuario los paths devueltos + un breve resumen. **Razón**: el valor del slice es el **determinismo** — si el LLM redacta el cuerpo se pierde; su rol es orquestar (decidir cuándo reportar) y comentar, no formatear. **Trade-off**: el LLM podría seguir generando prosa redundante; se mitiga con INSTRUCTIONS claras, pero el reporte canónico es siempre el del generador.

### D-008 — Comando CLI `nexus report` con flag opcional `--audit`
`{decision.d008}` Añadir `@app.command() def report(...)` en `{ref.cli}`: carga findings (`list_all(make_engine())`), genera md+html en `{redline.reports_dir}` (vía generador + writer), imprime ambos paths con Rich. Flag opcional `--audit` (bool) → lee `{redline.audit_path}` vía `{module.audit_reader}` y adjunta un **apéndice de audit-trail** (lista plana cronológica) al final del reporte — prueba de que las acciones intrusivas pasaron por HITL (`{redline.lab}`). `{module.audit_reader}` es mínimo: `read_audit(path) -> list[dict]`, tolera fichero ausente → `[]`, salta líneas corruptas. Ubicación de `read_audit`: en `{module.generator}` (cohesión con el render del apéndice) o un hermano `audit_reader.py`; se elige `{module.generator}` por simplicidad (un solo import desde CLI y tools). **Razón**: un comando CLI directo cierra el loop sin arrancar el workflow multi-agente (útil para regenerar reportes de findings ya persistidos); el `--audit` aporta la cadena de custodia HITL. **Trade-off**: sin filtros (`--severity`/`--target`) en esta versión — Known Gap. El apéndice es lista plana, **sin** correlación id audit↔finding (Non-Goal explícito): el audit log no guarda `finding.id`.

## Interfaces / Data Contracts

### Generador puro — `{module.generator}`

```python
# src/nexus/reporting/generator.py  (NUEVO, puro)
from datetime import datetime
from nexus.models.finding import Finding

# {iface.build_md}
def build_markdown_report(
    findings: list[Finding],
    *,
    target: str | None = None,
    generated_at: datetime | None = None,
    audit: list[dict] | None = None,
) -> str: ...

# {iface.build_html}
def build_html_report(
    findings: list[Finding],
    *,
    target: str | None = None,
    generated_at: datetime | None = None,
    audit: list[dict] | None = None,
) -> str: ...
```

Contrato: **puro** (sin DB/red/LLM), **determinista** dado `(findings, target, generated_at, audit)`. `generated_at=None` → no se llama `datetime.now` dentro; el render omite/placeholdea la línea de fecha de forma estable. `audit=None` o `[]` → sin apéndice. Helpers puros internos (no exportados, pero parte del contrato de comportamiento):

- `{helper.group_by_owasp}` `group_by_owasp(findings) -> dict[str, list[Finding]]` — clave = `owasp_ref[0]` o `{group.otros}` si vacío; preserva la lista por grupo.
- `{helper.sort_by_severity}` `sort_by_severity(findings) -> list[Finding]` — orden por `{finding.severity_order}`, desempate `timestamp` asc.
- `{helper.summary}` `summarize(findings) -> dict` — `{"total": N, "by_severity": {sev: n}, "by_owasp": {group: n}}`.
- `{helper.severity_class}` `severity_class(sev) -> str` y su color CSS (solo en el camino HTML).

### Extensión del writer — `{module.writer}`

```python
# build_report_filename gana un parámetro ext (default "md", backward-compat):
def build_report_filename(target: str, *, now: datetime | None = None, ext: str = "md") -> str: ...
#   name = f"{ts}-{slug}.{ext}"  (resto del saneo Windows-safe intacto)

# write_report SIN CAMBIOS de firma (default .md):
def write_report(markdown: str, *, target: str, reports_dir: Path | str = Path("./reports"), now: datetime | None = None) -> Path: ...

# NUEVO sibling para HTML:
def write_report_html(html: str, *, target: str, reports_dir: Path | str = Path("./reports"), now: datetime | None = None) -> Path: ...
#   usa build_report_filename(target, now=now, ext="html"); escribe UTF-8.
```

### Tools — `{pattern.report_tools}`

```python
# src/nexus/tools/report/  (NUEVO)
from agent_framework import tool

@tool(approval_mode="never_require")          # NO @guard — ver {decision.d006}
def report_markdown() -> str: ...             # {iface.tool_md}

@tool(approval_mode="never_require")          # NO @guard
def report_html() -> str: ...                 # {iface.tool_html}
```

Comportamiento de cada tool: `engine = make_engine(); findings = list_all(engine)`; `now = datetime.now(timezone.utc)`; `body = build_*_report(findings, generated_at=now)`; `path = write_report[_html](body, target=<target representativo o "all">, now=now)`. Retorno `{pattern.json_return}`:

```json
{
  "path": "<abs path al .md|.html>",
  "count": 7,
  "by_severity": {"critical": 1, "high": 2, "medium": 3, "low": 1},
  "by_owasp": {"A01:2021": 2, "A03:2021": 4, "Otros / Sin categoría": 1}
}
```

En error (DB ausente / fallo de escritura): `{"path": null, "count": 0, "by_severity": {}, "by_owasp": {}, "error": "<Tipo>: <msg>"}`. Nota de target: como `list_all` cruza targets, el nombre de fichero usa un target representativo (p. ej. el del primer finding) o el literal `"all"`; se documenta en el docstring de la tool.

### CLI — `{iface.cli_report}`

```python
@app.command()
def report(
    audit: bool = typer.Option(False, "--audit", help="Adjunta apéndice del audit-trail (prueba HITL)."),
    reports_dir: Path = typer.Option(Path("./reports"), "--reports-dir", help="Carpeta destino."),
) -> None: ...
```

Comportamiento: carga findings; si vacío → aviso y `return`. `audit_entries = read_audit(CONFIG.audit_path) if audit else None`. `now = datetime.now(timezone.utc)`. Genera md + html (pasando `audit=audit_entries`), escribe ambos, imprime los dos paths con Rich (línea propia cada uno, sin truncar — mirror del estilo de `_print_pentest_summary`).

### Audit reader — `{module.audit_reader}`

```python
def read_audit(path: Path) -> list[dict]: ...
#   abre path; por línea: strip → si vacía, skip; json.loads → si falla, skip (best-effort);
#   fichero ausente (FileNotFoundError) → []. NUNCA lanza.
```

Cada dict tiene la forma escrita por `nexus.safety.audit.record`: `{timestamp, tool, target_raw, target_resolved, risk, decision, reason}`. El apéndice los lista cronológicamente como tabla/lista plana.

### Estructura del reporte markdown (`{iface.build_md}`)

```
# Reporte de Pentest — Nexus
Generado: <generated_at ISO o "—">  ·  Target: <target o "varios">

## Resumen ejecutivo
- Total de findings: N
- Por severidad: critical X · high X · medium X · low X · info X
- Por OWASP: A01:2021 X · A03:2021 X · Otros / Sin categoría X

## A01:2021 — <n findings>
### [CRITICAL] <title>
- Target: <target>  ·  Timestamp: <ts ISO>  ·  OWASP: A01:2021
- Descripción: <description>
- Evidencia (proof-of-exploit):
  ```
  <evidence — payload + respuesta>
  ```
- Remediación: <remediation>
- (opcional) raw_output:
  ```
  <json.dumps(raw_output)>   # omitido si vacío
  ```
### [HIGH] <title>
...

## A03:2021 — <n findings>
...

## Otros / Sin categoría — <n findings>
...

## Apéndice — Audit trail        # solo si audit no es None
| timestamp | tool | target | risk | decision | reason |
| ... |
```

### Estructura del reporte HTML (`{iface.build_html}`)

`<!DOCTYPE html>` → `<head>` con `<meta charset>` + `<style>` inline (clases `.sev-critical/.sev-high/.sev-medium/.sev-low/.sev-info`, layout de tarjetas, tabla del resumen). `<body>`: `<h1>` título + línea de generado/target; sección "Resumen ejecutivo" (tabla); por cada grupo OWASP un `<section>` con `<h2>` y, por finding, una `<article class="finding sev-...">` con título, badges (severidad/owasp/target/timestamp), descripción, bloque `<pre class="evidence">` (escapado), remediación, y `<details><summary>raw_output</summary><pre>...</pre></details>` colapsado (escapado). Apéndice de audit en `<table>` si `audit` no es None. **Todo** valor derivado de finding pasa por `html.escape` (`{decision.d004}`).

## Do's and Don'ts

- **DO** pasar **todo** string derivado de finding por `html.escape` antes de interpolarlo en HTML — incluido `evidence`, `raw_output` serializado y `target`. **Razón**: los findings llevan payloads/respuestas controladas por el atacante (`<script>`, comillas, etc.); sin escapar, el reporte HTML es un vector de XSS contra quien lo abra (`{decision.d004}`).
- **DO** mantener `{module.generator}` **puro**: sin `import` de `nexus.storage`, `httpx` ni `agent_framework`; recibe `list[Finding]`, devuelve `str`. **Razón**: testeable con findings fabricados, determinista, sin I/O en el camino de test (`{decision.d001}`).
- **DO** inyectar `generated_at` desde el caller (tool/CLI) con `datetime.now(timezone.utc)`; en el generador, `None` → render estable. **Razón**: `datetime.now` dentro de la función pura rompería el determinismo y los snapshots de test (`{decision.d001}`).
- **DO** ordenar grupos por `{owasp.order}` y findings por `{finding.severity_order}` con desempate por `timestamp`. **Razón**: mismo set de findings → byte-idéntico reporte, sin depender del orden que devuelva `list_all` (`{decision.d002}`).
- **DON'T** poner `@guard` en `{iface.tool_md}` / `{iface.tool_html}`. **Razón**: el gateway gatea acciones de red intrusivas **contra un target** (scope/HITL/kill-switch); generar un reporte local de la DB no lo es — no hay `target` que validar contra el allowlist, no se tocan el lab (`{decision.d006}`).
- **DON'T** generar el cuerpo del reporte con el LLM. **Razón**: se perdería el determinismo, que es el valor entero del slice; el ReportAgent **invoca** los renderers, no redacta (`{decision.d007}`).
- **DON'T** añadir dependencias (Jinja2, markdown2, weasyprint...). **Razón**: HTML self-contained con string template + CSS inline cumple el objetivo zero-deps (`{decision.d004}`, Non-Goals).
- **DON'T** romper la firma de `write_report` ni su default `.md`. **Razón**: callers actuales (`{ref.cli}` pentest) dependen de ella; la extensión es aditiva (`ext=` + sibling) (`{decision.d005}`).
- **DON'T** escribir a la DB ni mutar findings desde el reporting. **Razón**: el slice es read-only sobre la DB; cualquier escritura sería un efecto colateral inesperado (Non-Goals).
- **DON'T** intentar correlacionar entradas de audit con findings por id. **Razón**: el audit log no guarda `finding.id`; el apéndice es una lista plana cronológica (Non-Goal `{decision.d008}`).

## Risks

- **Inyección HTML desde findings** (alto impacto): un payload XSS en `evidence`/`raw_output` ejecutándose al abrir el reporte. **Mitigación**: `html.escape` exhaustivo de todo string derivado de finding (`{decision.d004}`); test dedicado con un finding cuyo `evidence` contiene `<script>alert(1)</script>` verificando que aparece escapado (`&lt;script&gt;`). Riesgo residual si se olvida un campo nuevo → el helper de render centraliza el escape en un único punto.
- **`owasp_ref` ausente o no-canónico** (medio): findings sin ref van a `{group.otros}`; refs con formato inesperado (no `Axx:2021`) se agrupan por su literal tal cual — puede fragmentar grupos. **Mitigación**: documentado como Non-Goal (sin normalización en v1); `{group.otros}` siempre presente como catch-all; `{owasp.order}` ordena lexicográficamente sin asumir formato.
- **Sets de findings grandes** (medio): un reporte con cientos de findings + `raw_output` voluminoso genera HTML pesado. **Mitigación**: `raw_output` en `<details>` colapsado (`{decision.d003}`); el generador es streaming-friendly conceptualmente (concatena strings); si crece, paginar/truncar `raw_output` en v2 (Known Gap).
- **Seguridad del nombre de fichero reutilizado** (bajo): el reporte HTML reusa `build_report_filename`, que ya sanea Windows-unsafe chars vía `_WINDOWS_UNSAFE_RE` y slug. **Mitigación**: la reutilización hereda el saneo; el único cambio es `ext`, que el caller pasa como literal controlado (`"md"`/`"html"`), no derivado de finding — sin path traversal.
- **Determinismo roto por `now` interno** (bajo): si alguien llama `datetime.now` dentro del generador. **Mitigación**: `{decision.d001}` lo prohíbe explícitamente; test de snapshot con `generated_at` fijo que fallaría si el output variase entre runs.
- **Audit log ausente o corrupto** (bajo): `--audit` sin `./audit.log` o con líneas truncadas. **Mitigación**: `{module.audit_reader}` tolera ausencia → `[]` y salta líneas corruptas best-effort; el apéndice simplemente no aparece o aparece parcial.

## Iteration Guide

- **Empezar por el núcleo puro**: implementar `{module.generator}` (helpers + `{iface.build_md}` primero, luego `{iface.build_html}`) con tests deterministas sobre `list[Finding]` fabricados — incluir el caso de inyección y el caso sin `owasp_ref`. Esto valida `{decision.d001}`-`{decision.d004}` sin tocar I/O.
- **Después el writer**: extender `{module.writer}` con `ext=` + `write_report_html`, test de `build_report_filename(..., ext="html")` y backward-compat del `.md`.
- **Luego las tools**: `{pattern.report_tools}` mirror de `{ref.findings_query}` (try/except, JSON-string); test que mockea/usa una DB temporal y verifica el shape de retorno + que el fichero se escribió.
- **Luego el cableado**: añadir las 2 tools a `{ref.report_agent}` y reescribir INSTRUCTIONS (`{decision.d007}`).
- **Por último el CLI**: `{iface.cli_report}` + `{module.audit_reader}` (`{decision.d008}`), test del comando con `--audit` ausente (→ sin apéndice) y presente.
- **Punto de extensión v2**: PDF (nuevo renderer + `write_report_pdf`), filtros en `nexus report`, normalización canónica de OWASP refs, cross-reference de findings multi-ref, truncado de `raw_output` grande.

## Known Gaps

- **Finding multi-ref aparece bajo un solo grupo** (`owasp_ref[0]`): no hay cross-reference en otros grupos (`{decision.d002}`). Aceptado por determinismo; v2 podría añadir un índice "ver también".
- **Sin normalización de OWASP refs**: refs no-canónicos se agrupan por literal; sin mapeo a las 10 categorías canónicas con nombre legible (p. ej. "A03:2021 — Injection"). v2.
- **Sin filtros en `nexus report`**: se reporta `list_all` completo; sin `--severity`/`--target`/rango de fechas. v2.
- **Apéndice de audit sin correlación a findings**: lista plana cronológica, no un join por id (el audit log no guarda `finding.id`) — Non-Goal explícito.
- **Sin truncado/paginación de `raw_output`**: sets enormes producen HTML pesado; mitigado por `<details>` colapsado pero no acotado. v2.
- **Target del nombre de fichero cuando hay multi-target**: las tools/CLI usan un target representativo o `"all"`; no se genera un reporte por target. v2 (`nexus report --split-by-target`).
- **Ubicación de `read_audit`**: propuesta en `{module.generator}`; si el implementador prefiere `src/nexus/reporting/audit_reader.py` hermano, es un detalle libre siempre que la firma se respete.

## PLANNING COMPLETE
