# Arquitectura de Nexus Fase 2

> Diseño concreto del sistema multi-agente. Decisiones tomadas, no abiertas.
> Derivado de `agent_framework_patterns.md` y `tools_candidatas.md`.
>
> Patrón elegido: **HandoffBuilder** con triaje + 3 especialistas + reporter.
> Stack: Microsoft Agent Framework 1.0.1 + Ollama (qwen3:8b primario).

## 1. Vista general

```
                        ┌─────────────────┐
                        │   Usuario CLI   │
                        │ nexus pentest   │
                        │   --target X    │
                        └────────┬────────┘
                                 │
                                 ▼
                ┌────────────────────────────────┐
                │    HandoffBuilder Workflow     │
                │   (agent_framework 1.0 GA)     │
                └────────────────┬───────────────┘
                                 │
                                 ▼
                      ┌─────────────────────┐
                      │    TriageAgent      │  ◄── start
                      │  nmap · http_probe  │
                      │      dir_brute      │
                      └─┬─────────┬────────┬┘
                        │         │        │
           ┌────────────┘         │        └───────────┐
           ▼                      ▼                    ▼
   ┌───────────────┐      ┌─────────────┐      ┌──────────────┐
   │   WebAgent    │      │ CredsAgent  │      │ NetworkAgent │
   │  sqli · xss   │      │ default_cr  │      │ banner_vuln  │
   │  jwt · secret │      │   bruteforce│      │ smb · ssl    │
   └───────┬───────┘      └──────┬──────┘      └───────┬──────┘
           │                     │                     │
           └─────────────────────┼─────────────────────┘
                                 │  (handoff → reporter cuando hay findings
                                 │             suficientes o stall)
                                 ▼
                      ┌─────────────────────┐
                      │    ReportAgent      │
                      │ report_md · html    │
                      └──────────┬──────────┘
                                 │
                                 ▼
                        [salida final]
                          findings/
                          report.md
                          report.html
```

Características clave:

- **Handoff descentralizado**: cada agente decide a quién pasar el turno,
  vía tool sintética `handoff_to_<agent>` inyectada automáticamente por
  `HandoffBuilder`.
- **Todos los especialistas pueden volver a Triage** para pedir más
  información; Triage puede re-rutear a otro especialista.
- **Findings compartidos** vía tool `findings_query` que lee del storage
  común.
- **Terminación**: condición custom — cuando el estado llega a
  `ReportAgent` y éste produce un finding de tipo `report_generated`, el
  workflow termina.

## 2. Catálogo de agentes

Cada agente se construye con el patrón que Fase 1 ya estableció: un
`ChatAgent` sobre `OllamaChatClient`, con tools decoradas con
`@ai_function`. Triage reutiliza tal cual las tools que ya existen;
Web/Creds/Network/Report reciben tools nuevas.

### 2.1 TriageAgent

| Campo | Valor |
|---|---|
| Rol | Reconocimiento inicial y routing |
| Tools | `nmap_scan`, `http_probe`, `dir_brute`, `findings_query` |
| Puede hacer handoff a | `WebAgent`, `CredsAgent`, `NetworkAgent`, `ReportAgent` |
| Llega handoff desde | (es el start_agent) |

**Instructions (borrador)**: "Eres el agente de triaje de Nexus. Tu
trabajo es hacer reconocimiento inicial sobre el target y decidir qué
especialista debe continuar. Usa nmap_scan, http_probe y dir_brute para
mapear el target. Cuando termines, haz handoff al especialista más
apropiado: WebAgent si hay HTTP/HTTPS abierto, NetworkAgent si hay puertos
de red no-web (SMB, SSH, FTP, DB), CredsAgent si detectas paneles de
autenticación. Si no hay nada que atacar, haz handoff a ReportAgent. No
ejecutes nunca ataques activos tú mismo."

### 2.2 WebAgent

| Campo | Valor |
|---|---|
| Rol | Explotación de aplicaciones web |
| Tools | `sqli_probe`, `xss_probe`, `jwt_inspector`, `secret_finder`, `findings_query` |
| Handoff a | `TriageAgent` (si necesita re-recon), `CredsAgent` (si encuentra login), `ReportAgent` |
| Llega handoff desde | `TriageAgent` típicamente |

**Instructions (borrador)**: "Eres el especialista en explotación web de
Nexus. Recibes el control cuando el triaje ha detectado HTTP/HTTPS. Usa
sqli_probe y xss_probe sobre los endpoints interesantes que haya en
findings (consulta con findings_query). Si ves responses con tokens JWT,
pásalos por jwt_inspector. secret_finder detecta creds/API keys expuestas.
Cuando agotes caminos, haz handoff a CredsAgent si encontraste un login,
o ReportAgent si no hay más que hacer."

### 2.3 CredsAgent

| Campo | Valor |
|---|---|
| Rol | Ataques sobre credenciales |
| Tools | `default_creds_tester`, `service_bruteforce`, `findings_query` |
| Handoff a | `TriageAgent`, `WebAgent` (si compromete login web), `ReportAgent` |
| Flag `--confirm` | pide confirmación humana antes de `service_bruteforce` |

**Instructions (borrador)**: "Eres el especialista en credenciales de
Nexus. Tu prioridad: probar credenciales por defecto con
default_creds_tester antes de cualquier cosa. Si eso falla, usa
service_bruteforce con wordlist corta sobre servicios detectados (SSH,
FTP, HTTP Basic, SMB). Detecta lockouts y para si los ves. Tras un hit
válido, haz handoff a WebAgent o ReportAgent según corresponda."

### 2.4 NetworkAgent

| Campo | Valor |
|---|---|
| Rol | Análisis de red e infraestructura |
| Tools | `banner_vuln_matcher`, `smb_enum`, `ssl_inspect`, `findings_query` |
| Handoff a | `TriageAgent`, `CredsAgent` (si encuentra SMB), `ReportAgent` |

**Instructions (borrador)**: "Eres el especialista en red e infra de
Nexus. Recibes control cuando hay puertos no-web abiertos. Ejecuta
banner_vuln_matcher sobre los findings de nmap para buscar CVEs conocidos.
Si detectas SMB (139/445), usa smb_enum. Si hay HTTPS, usa ssl_inspect
para cert/ciphers/vulns. Handoff a CredsAgent si SMB permite null
sessions, o ReportAgent cuando termines."

### 2.5 ReportAgent

| Campo | Valor |
|---|---|
| Rol | Consolidación y salida |
| Tools | `report_markdown`, `report_html`, `findings_query` |
| Handoff a | — (termina el workflow) |

**Instructions (borrador)**: "Eres el agente de reportería de Nexus. Cuando
recibas control, consulta todos los findings con findings_query, genera el
reporte markdown con report_markdown y el HTML con report_html. No hagas
handoff a nadie; el workflow termina contigo."

## 3. Estructura de módulos

Extensión del layout actual. Nada se rompe — Fase 1 sigue funcionando en
`nexus recon` (lo mantenemos como smoke test).

```
src/nexus/
├── __main__.py                     # CLI: + nexus pentest
├── config.py                       # + secciones smb/https
├── models/
│   └── finding.py                  # (sin cambios, sigue normalize_target)
├── storage/
│   └── (sin cambios)
├── tools/
│   ├── nmap/                       # existente, sin cambios
│   ├── http_probe/                 # existente, sin cambios
│   ├── dir_brute/                  # existente, sin cambios
│   ├── sqli_probe/                 # NUEVO
│   │   ├── __init__.py
│   │   ├── core.py
│   │   ├── payloads.py
│   │   ├── rules.py
│   │   └── tool.py
│   ├── xss_probe/                  # NUEVO
│   ├── jwt_inspector/              # NUEVO
│   ├── secret_finder/              # NUEVO (regex + rules)
│   ├── default_creds/              # NUEVO
│   ├── service_bruteforce/         # NUEVO (ssh/ftp/http-basic/smb)
│   ├── banner_vuln/                # NUEVO (+ CVE embedded DB)
│   ├── smb_enum/                   # NUEVO
│   ├── ssl_inspect/                # NUEVO
│   └── meta/
│       └── findings_query.py       # NUEVO (tool que lee del storage)
├── reporting/                      # NUEVO módulo
│   ├── __init__.py
│   ├── markdown.py                 # render report_md
│   ├── html.py                     # render report_html (template estático)
│   └── templates/
│       └── report.html             # template Jinja2 o f-strings
├── agents/
│   ├── recon.py                    # Fase 1 — se queda como está
│   ├── hello_world.py              # Fase 0 — se queda
│   ├── triage.py                   # NUEVO (= recon refactorizado)
│   ├── web.py                      # NUEVO
│   ├── creds.py                    # NUEVO
│   ├── network.py                  # NUEVO
│   ├── reporter.py                 # NUEVO
│   └── pentest.py                  # NUEVO — orquestador Handoff
└── ui/
    ├── live.py                     # EXTENDER — maneja HandoffSentEvent
    └── handoff_renderer.py         # NUEVO — pinta la topología activa
```

Convención: **cada tool es un paquete** con `core.py` (lógica pura,
testeable sin Ollama) + `tool.py` (el decorador `@ai_function` que la
expone al agente) + `rules.py` si hay clasificación. Igual que Fase 1.

## 4. Flujo de findings compartidos

Problema: si el WebAgent necesita saber qué endpoints encontró dir_brute,
hay dos opciones.

### 4.1 Opción elegida: `findings_query` como tool

```python
# src/nexus/tools/meta/findings_query.py
from agent_framework import ai_function

@ai_function(
    name="findings_query",
    description="Consulta findings previos de otros agentes.",
)
def findings_query(
    target: str | None = None,
    severity: str | None = None,
    tool: str | None = None,
    limit: int = 20,
) -> list[dict]:
    """Devuelve findings del storage filtrados."""
    from nexus.storage import list_findings
    rows = list_findings(target=target, severity=severity, tool=tool, limit=limit)
    return [r.to_dict() for r in rows]
```

**Ventaja**: desacopla al agente de la DB; se pide sólo lo relevante;
reduce el tamaño del contexto inyectado.

**Desventaja**: el agente tiene que saber qué pedir. Mitigamos con
instructions claras y un summary inicial en el handoff prompt.

### 4.2 Inyección en el handoff (complementario)

Cuando Triage hace handoff a Web, el mensaje incluye un resumen corto
("Triage encontró X findings, N críticos. Target: ..."). Esto se hace con
un middleware simple antes del handoff — AF expone este hook.

## 5. Reglas de handoff y terminación

### 5.1 Topología explícita (preferida a mesh default)

```python
(HandoffBuilder()
    .participants([triage, web, creds, network, reporter])
    .with_start_agent(triage)
    .add_handoff(triage, [web, creds, network, reporter])
    .add_handoff(web, [triage, creds, reporter])
    .add_handoff(creds, [triage, web, reporter])
    .add_handoff(network, [triage, creds, reporter])
    # reporter no tiene add_handoff → es sumidero
    .with_termination_condition(lambda msgs: _has_report(msgs))
    .build())
```

### 5.2 Termination condition

```python
def _has_report(messages: list[Message]) -> bool:
    """True si el ReportAgent ya produjo reporte (finding tipo report_generated)."""
    for m in reversed(messages):
        if getattr(m, "tool_result", None) and "report_generated" in str(m):
            return True
    return False
```

Fallback: `max_rounds=15` como safety net (no expuesto en `HandoffBuilder`
directamente — hay que envolver con un workflow externo o usar
checkpointing + conteo). A revisar durante implementación.

## 6. UI live (extensión de `ui/live.py`)

Fase 1 maneja eventos `text`, `text_reasoning`, `function_call`,
`function_result`. Fase 2 añade:

- `HandoffSentEvent`: emitido cuando un agente pasa el turno. Campos:
  `source_agent`, `target_agent`, `reason`.
- `agent_started` / `agent_finished` (implícitos vía framework): pintar
  panel del agente activo.

### Layout propuesto de la UI

```
┌─────────────────────────────────────────────────────────┐
│  NEXUS · pentest http://127.0.0.1:3000 · 00:02:45       │
├──────────────────────┬──────────────────────────────────┤
│   Workflow           │   Agente activo: WebAgent        │
│   ● Triage   ✓       │   ┌─────────────────────────────┐│
│   │          → Web   │   │ ▸ sqli_probe(/rest/login)   ││
│   ● Web      …       │   │ ▸ xss_probe(/search)        ││
│   ○ Creds    ·       │   │                             ││
│   ○ Network  ·       │   │ [streaming reasoning]       ││
│   ○ Report   ·       │   │                             ││
│                      │   └─────────────────────────────┘│
├──────────────────────┴──────────────────────────────────┤
│  Findings (hasta ahora):                                │
│   critical:1  high:3  medium:5  low:2  info:8           │
└─────────────────────────────────────────────────────────┘
```

Nuevo módulo `ui/handoff_renderer.py` mantiene el estado de "quién está
activo, quién ha terminado" y se re-renderiza en cada tick.

## 7. Lab ampliado

### 7.1 docker-compose actualizado

```yaml
services:
  juice-shop:        # existente
    image: bkimminich/juice-shop
    ports: ["3000:3000"]

  webgoat:           # existente
    image: webgoat/webgoat
    ports: ["8080:8080"]

  dvwa:              # existente
    image: vulnerables/web-dvwa
    ports: ["8081:80"]

  samba:             # NUEVO — para smb_enum
    image: dperson/samba
    environment:
      - USERID=1000
      - GROUPID=1000
    command: >
      -u "test;test"
      -s "public;/share;yes;no;yes;all"
      -s "private;/private;no;no;no;test"
    ports: ["139:139", "445:445"]
    volumes:
      - ./lab/samba/share:/share
      - ./lab/samba/private:/private

  juice-https:       # NUEVO — reverse proxy HTTPS self-signed
    image: caddy:2
    ports: ["3443:443"]
    volumes:
      - ./lab/caddy/Caddyfile:/etc/caddy/Caddyfile
    depends_on: [juice-shop]
```

### 7.2 Caddyfile

```
:443 {
    tls internal          # self-signed gestionado por Caddy
    reverse_proxy juice-shop:3000
}
```

Resultado: Juice Shop disponible en HTTP (3000) y en HTTPS self-signed
(3443) para testear `ssl_inspect` sin cambiar la app original.

### 7.3 Script `lab.ps1` actualizado

Añadir `docker compose up -d samba juice-https` al arranque y sus checks
en `lab.ps1 status`.

## 8. CLI de Fase 2

### 8.1 Nuevo comando

```
nexus pentest --target http://127.0.0.1:3000 [--confirm] [--max-rounds N]
                                             [--skip creds,network]
                                             [--report-dir ./reports/]
```

### 8.2 Flags

- `--target`: obligatorio, URL o host.
- `--confirm`: pide input humano antes de acciones agresivas
  (bruteforce, smb_enum intensivo).
- `--max-rounds`: tope de rondas handoff (default 15).
- `--skip`: lista de agentes a excluir (`creds,network`). Útil para
  debug y pruebas puntuales.
- `--report-dir`: dónde escribir `report.md` y `report.html`.

### 8.3 Comando `nexus recon` se mantiene

Como modo rápido / smoke test del pipeline Fase 1 (un único agente).
Sirve de benchmark: si `nexus recon` rompe, `nexus pentest` también.

## 9. Plan de implementación

Ordenado por dependencias. Cada paso lleva su milestone verificable.

### Milestone A — Infra y lab (~1-2 jornadas)

- A.1 Ampliar `docker-compose.yml` con Samba y Caddy HTTPS.
- A.2 Actualizar `lab.ps1` (up/down/status).
- A.3 Verificar: `nmap -p 139,445 localhost` y `curl -k https://localhost:3443`.

### Milestone B — Tooling compartido (~0.5 jornada)

- B.1 Crear `tools/meta/findings_query.py` + tests.
- B.2 Extender `storage` si hace falta (seguramente no — ya tenemos
  `list_findings`).

### Milestone C — Tools Web (~4 jornadas)

- C.1 `sqli_probe/` (core + payloads + rules + tool + tests).
- C.2 `xss_probe/`.
- C.3 `secret_finder/`.
- C.4 `jwt_inspector/`.

Verificable contra Juice Shop: cada tool produce findings esperados.

### Milestone D — Tools Network (~3 jornadas)

- D.1 `banner_vuln/` con CVE DB embebida (top ~200).
- D.2 `smb_enum/` con `impacket`.
- D.3 `ssl_inspect/`.

### Milestone E — Tools Creds (~2 jornadas)

- E.1 `default_creds/`.
- E.2 `service_bruteforce/` con lockout detection y flag `--confirm`.

### Milestone F — Reporting (~1.5 jornadas)

- F.1 `reporting/markdown.py`.
- F.2 `reporting/html.py` con template estático.
- F.3 Tests de rendering sobre findings sintéticos.

### Milestone G — Agentes + orquestación (~2 jornadas)

- G.1 Refactor `agents/recon.py` → `agents/triage.py` (mismo código,
  rename). Mantener `recon.py` como wrapper compat.
- G.2 Crear `web.py`, `creds.py`, `network.py`, `reporter.py` (cada uno
  `build_X_agent(client, model)` siguiendo el patrón de `recon.py`).
- G.3 Crear `agents/pentest.py` — construye el `HandoffBuilder` con los
  5 agentes, aplica topología, devuelve `Workflow`.

### Milestone H — UI + CLI (~1 jornada)

- H.1 Extender `ui/live.py` con `HandoffSentEvent` y panel topológico.
- H.2 Crear `ui/handoff_renderer.py`.
- H.3 Añadir comando `nexus pentest` en `__main__.py`.

### Milestone I — E2E + documentación (~1 jornada)

- I.1 Run completo contra Juice Shop: verificar todos los especialistas
  se activan y el reporte se genera.
- I.2 Run contra WebGoat y DVWA.
- I.3 Actualizar README.
- I.4 Grabar un GIF demo (opcional).

**Esfuerzo total estimado: ~15-17 jornadas.**

## 10. Riesgos y mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| qwen3:8b falla al elegir `handoff_to_X` | Media | Alta | (1) Probar con un test sintético aislado antes de todo Milestone G. (2) Si falla, plan B: `SequentialBuilder` con un único WebAgent-gordo. |
| `impacket` añade complejidad de instalación | Baja | Media | Confinarla a `smb_enum`; tool falla graceful si falta, no rompe el workflow. |
| Rondas infinitas de handoff | Media | Alta | `max_rounds=15` hard + termination condition. Logging de cada handoff con contador. |
| Los agentes generan findings duplicados del mismo bug | Alta | Baja-Media | Deduplicación en `storage` por tupla `(tool, target, title)` hash. |
| La UI Rich se mueve mucho y es ilegible | Media | Media | Opción `--no-live` que sólo loguea línea a línea. Ya la implementamos en Fase 1 parcialmente. |
| Tiempo total por ejecución > 10 min | Alta | Media | Métricas por tool; posibilidad de aislar timeout por agente. Aceptable si es lab. |
| Reporte HTML grande (findings = cientos) | Baja | Baja | Paginación básica con anclas internas. |

## 11. Criterio de cierre de Fase 2

Fase 2 se considera cerrada cuando se cumplen **todos** estos puntos:

- [ ] `nexus pentest --target http://127.0.0.1:3000` completa sin error y
      genera `report.md` + `report.html` en `./reports/`.
- [ ] Los 5 agentes se activan al menos una vez en el run Juice Shop.
- [ ] Coverage de findings:
  - ≥1 critical en Juice Shop (ej: SQLi en login).
  - ≥3 high (XSS, jwt_inspector, default_creds).
  - ≥5 medium.
- [ ] Full suite `pytest -v` verde (incluye tests de nuevas tools y
      orchestrator).
- [ ] Sin errores de rondas infinitas ni de handoff loops.
- [ ] `nexus recon` (Fase 1) sigue funcionando como smoke test.
- [ ] README actualizado con ejemplos.

## 12. Fase 3 preview (fuera de scope)

Cosas que NO están en Fase 2 pero que el diseño permite enchufar:

- Magentic como alternativa opcional al Handoff (`nexus pentest --orchestrator magentic`).
- Exponer Nexus como servidor MCP (AF 1.0 lo soporta nativo con
  `MCPStreamableHTTPTool`).
- Tier 2 de tools (`api_enum`, `cors_probe`, `ssrf_probe`, OAST propio).
- Chain explotaciones: tool `exploit_chain` que toma credenciales sacadas
  por CredsAgent y las prueba en endpoints encontrados por WebAgent.
- Modo adversary emulation con TTPs MITRE ATT&CK etiquetadas.
