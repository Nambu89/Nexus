# Tools candidatas para Nexus Fase 2

> Catálogo de herramientas propuestas. No es compromiso — Fernando marca el
> shortlist final. Cada tool lleva su "por qué", esfuerzo estimado y encaje
> con patrones multi-agente.

## Criterios de selección

Antes de la lista, los criterios con los que estoy priorizando:

- **Encaje con el lab existente**: si Juice Shop / WebGoat / DVWA ya
  exponen el bug, la tool aporta valor didáctico inmediato.
- **Simplicidad**: preferir implementación pura Python vs envolver binarios
  externos. Regla: "si se puede en ~200 líneas con httpx/dnspython, in-house".
- **Señal útil para findings**: que pueda producir `Finding` con severity
  razonable. Tools que sólo devuelven "OK/KO" binario son de bajo valor.
- **Aprovecha el stack actual**: httpx, SQLAlchemy, python-nmap ya están
  integrados. No añadir dependencias pesadas salvo que el aprendizaje
  lo justifique.

Campos de cada ficha:

- **Esfuerzo**: XS (1-2 h) · S (media jornada) · M (1 día) · L (2-3 días) · XL (semana+)
- **Señal**: Bajo / Medio / Alto / Crítico (capacidad de generar findings
  accionables)
- **Agente sugerido**: con qué agente de Fase 2 encaja (Web/Network/Creds/
  Reporting).

---

## Categoría 1 — Web application (ofensivas)

### 1.1 `sqli_probe` ★ recomendado

Detección básica de SQL Injection mediante payloads canarios sobre
parámetros GET/POST y headers comunes (User-Agent, X-Forwarded-For).
Técnicas mínimas: error-based (detectar tags SQL en respuesta),
boolean-based (comparar respuesta con `' OR '1'='1` vs `' OR '1'='2`),
time-based opcional.

- **Dep**: httpx (ya). Opcional: `sqlparse` para detectar fingerprints
  DBMS en el error.
- **Esfuerzo**: M
- **Señal**: Crítico
- **Encaje lab**: Juice Shop (`/rest/user/login`), DVWA (vulns SQLi).
- **Agente**: Web
- **Notas**: arrancar por boolean-based puro, sin time-based (flaky en lab
  con latencia). Podemos copiar la estructura de `dir_brute` (core + rules).

### 1.2 `xss_probe` ★ recomendado

Detección de XSS reflected mediante canary strings únicos por request
(`<script>nxs_<uuid>_xss</script>`) y check si aparecen sin escapar en la
respuesta. Stored XSS sólo si el endpoint es claramente de persistencia
(registration, comentarios) y hay forma de leerlo de vuelta.

- **Dep**: httpx (ya).
- **Esfuerzo**: S
- **Señal**: Alto
- **Encaje lab**: Juice Shop (búsqueda, reviews), WebGoat (XSS lessons).
- **Agente**: Web
- **Notas**: canary-based es mucho más fiable que regex de `<script>`. Menos
  falsos positivos.

### 1.3 `jwt_inspector` ★ recomendado

Descomposición de JWT: header/payload decodificados, detecta `alg=none`,
secretos débiles contra wordlist pequeña (rockyou-top-1000), claims
peligrosos (admin=true, role=root), ausencia de `exp`.

- **Dep**: `python-jose` o implementación manual con `hmac`+`base64`.
  Preferir manual (dependencia más ligera).
- **Esfuerzo**: S
- **Señal**: Alto
- **Encaje lab**: Juice Shop emite JWT tras login (`/rest/user/login`
  devuelve `authentication.token`). DVWA no usa.
- **Agente**: Web (o Creds).
- **Notas**: puede ser una tool "estimulante" — tras `http_probe`, si en
  cookies o responses aparece un JWT, lo pasamos por aquí.

### 1.4 `api_enum`

Fuerza bruta de endpoints API REST/GraphQL con wordlist específica:
`/api/v1/users`, `/api/users/{id}`, `/graphql`, introspection queries si
es GraphQL, métodos HTTP raros (PUT, DELETE, OPTIONS) sobre endpoints
conocidos.

- **Dep**: httpx.
- **Esfuerzo**: S-M
- **Señal**: Medio-Alto
- **Encaje lab**: Juice Shop es una API REST + pseudo-GraphQL.
- **Agente**: Web
- **Notas**: extensión natural de `dir_brute`. Se podría fusionar como
  `dir_brute --mode api`.

### 1.5 `ssrf_probe`

Detección de Server-Side Request Forgery: enviar URLs que apunten a un
servidor OAST (out-of-band) controlado por nosotros y ver si llega una
request. Alternativa: URLs que apuntan a `http://127.0.0.1:<puerto>` y
comparar respuesta con la de una URL externa cualquiera.

- **Dep**: servidor HTTP local para OAST (pequeño `aiohttp.web` embebido).
- **Esfuerzo**: M-L (el servidor OAST añade complejidad).
- **Señal**: Alto
- **Encaje lab**: WebGoat tiene lesson de SSRF. Juice Shop en `/profile` con
  imageUrl.
- **Agente**: Web
- **Notas**: si queremos evitar OAST, versión "localhost" es suficiente para
  demostrar el ataque en lab.

### 1.6 `cors_probe`

Envía requests con `Origin: attacker.com` y analiza la respuesta de
`Access-Control-Allow-*`. Detecta wildcard + credentials, reflejo arbitrario
de origin, pre-flight débil.

- **Dep**: httpx.
- **Esfuerzo**: XS
- **Señal**: Medio
- **Encaje lab**: configuración laxa típica en apps de lab.
- **Agente**: Web
- **Notas**: muy barato de implementar, poco jugo — findings suelen ser
  severity `low/medium`.

### 1.7 `nuclei_style_runner`

Motor ligero inspirado en Nuclei: templates YAML con matchers (status,
regex, body contains, word) y operadores lógicos. El agente ejecuta un
conjunto de templates contra el target.

- **Dep**: `PyYAML`.
- **Esfuerzo**: L (motor) + variable según templates.
- **Señal**: Alto (si tenemos buenos templates)
- **Encaje lab**: todo lab cubierto si los templates lo cubren.
- **Agente**: Web (o Network si añadimos protocol templates).
- **Notas**: puede duplicar lo que ya hacen `dir_brute`/`http_probe`. Valor
  real si cargamos templates externos. Alternativa: descartar y mantener
  reglas hard-coded Python.

### 1.8 `ssl_inspect`

Análisis del certificado TLS y cipher suites: versión TLS soportada,
vigencia del cert, CN/SAN, self-signed, algoritmos débiles (RC4, 3DES),
vulns históricas (Heartbleed, ROBOT, POODLE) mediante signature probes.

- **Dep**: `ssl` stdlib + opcional `cryptography`.
- **Esfuerzo**: S
- **Señal**: Medio
- **Encaje lab**: parcial. Juice Shop suele ir en HTTP en lab; tendríamos
  que montar un target con HTTPS self-signed.
- **Agente**: Network
- **Notas**: útil si ampliamos el lab; marginal si seguimos en HTTP local.

---

## Categoría 2 — Network / infraestructura

### 2.1 `smb_enum`

Enumeración SMB: null sessions, listado de shares, usuarios/grupos via
enum4linux-equivalente. Típico contra Windows/Samba.

- **Dep**: `impacket` (pesada pero estándar de facto).
- **Esfuerzo**: M
- **Señal**: Alto
- **Encaje lab**: requiere añadir un container Samba/Windows al lab.
- **Agente**: Network
- **Notas**: alto valor de aprendizaje pero dep. pesada. Evaluar si ampliar
  lab lo justifica.

### 2.2 `service_bruteforce` (ssh/ftp/http-basic)

Bruteforce de credenciales sobre SSH, FTP, y HTTP Basic Auth. Wordlist
pequeña (~50 users × 100 passwords) para evitar maratones.

- **Dep**: `paramiko` (SSH), `ftplib` (stdlib), httpx (HTTP Basic).
- **Esfuerzo**: M
- **Señal**: Crítico si hay creds débiles.
- **Encaje lab**: DVWA tiene HTTP Basic, WebGoat tiene login.
- **Agente**: Creds
- **Notas**: cuidado con rate limits y locks — el modo "brute" debería
  detectar lockout (respuesta "account locked") y parar.

### 2.3 `banner_vuln_matcher`

Cruza los banners/versions que ya saca `nmap_scan` contra un set de
CVEs conocidos. Base de datos pequeña embebida (~200 CVEs top) o consulta
a vulners API (requiere API key).

- **Dep**: `requests` o DB embebida (JSON/SQLite).
- **Esfuerzo**: M (DB embebida) / S (API externa).
- **Señal**: Alto
- **Encaje lab**: cualquier servicio con banner.
- **Agente**: Network
- **Notas**: ideal para chainar tras `nmap_scan`. Fase posterior podría
  ampliar con NSE scripts.

---

## Categoría 3 — Credenciales / info gathering

### 3.1 `secret_finder`

Regex de credenciales/API keys en responses HTTP: AWS keys, Stripe tokens,
private keys, DB connection strings, Basic Auth headers. Similar a
trufflehog pero sobre tráfico.

- **Dep**: `re` (stdlib).
- **Esfuerzo**: XS-S
- **Señal**: Crítico cuando hay hit.
- **Encaje lab**: Juice Shop expone algunas creds en comentarios HTML.
- **Agente**: Web (pasa los responses). Alternativamente un agente
  "Exfiltration" que escanee findings anteriores.
- **Notas**: excelente coste/beneficio. Implementación trivial.

### 3.2 `subdomain_enum`

Enumeración de subdominios mediante (a) wordlist brute + DNS, (b) Certificate
Transparency logs (crt.sh API), (c) DNS zone transfer (AXFR) si aplica.

- **Dep**: `dnspython`, httpx.
- **Esfuerzo**: S
- **Señal**: Medio (solo tiene valor en targets reales, no en lab
  Docker local).
- **Encaje lab**: **bajo** — lab es todo localhost.
- **Agente**: Network / Recon
- **Notas**: descartable para MVP si seguimos sólo con lab. Retomar cuando
  apuntemos a dominios propios con autorización.

### 3.3 `default_creds_tester`

Lista corta de credenciales por defecto comunes (admin/admin,
root/toor, tomcat/s3cret, etc.) probadas contra endpoints de login
detectados. Versión minimalista de service_bruteforce.

- **Dep**: httpx + paramiko (si SSH).
- **Esfuerzo**: XS
- **Señal**: Crítico cuando hit.
- **Encaje lab**: apps con admin panel.
- **Agente**: Creds
- **Notas**: quick-win clásico de pentest. Barato.

---

## Categoría 4 — Reporting / outputs

### 4.1 `report_markdown` ★ recomendado

Genera un informe markdown estructurado a partir de los findings de la DB:
ejecutivo, técnico, por severidad, por target. Sustituye el actual
`nexus findings list`.

- **Dep**: stdlib, jinja2 opcional.
- **Esfuerzo**: S
- **Señal**: N/A (output puro).
- **Encaje lab**: universal.
- **Agente**: Reporting
- **Notas**: necesario para cerrar el flujo "de recon a entrega".

### 4.2 `report_html` ★ recomendado

Versión HTML del anterior: CSS embebido, collapsible sections por tool,
gráficos de severidad. Genera un fichero standalone shareable.

- **Dep**: jinja2 o f-strings multilinea. Opcional: chart.js vía CDN.
- **Esfuerzo**: S-M
- **Señal**: N/A.
- **Encaje lab**: universal.
- **Agente**: Reporting
- **Notas**: un único template grande es suficiente para MVP.

### 4.3 `exec_summary_llm`

Tool que llama al propio LLM con los findings y pide un executive summary
(1 párrafo para stakeholder no técnico). Se invoca desde el ReportAgent.

- **Dep**: el propio `OllamaChatClient`.
- **Esfuerzo**: XS
- **Señal**: N/A.
- **Encaje lab**: universal.
- **Agente**: Reporting
- **Notas**: tool que llama al LLM desde dentro de otro agente LLM — cuidado
  con loops, marcarla claramente como "summarization, no tool calling".

---

## Categoría 5 — Meta / soporte orquestación

### 5.1 `findings_query` ★ recomendado

Tool que permite a un agente consultar findings persistidos por agentes
anteriores: por target, severity, tool, o palabra clave en el título.
Esencial para que el `WebAgent` pueda decir "qué encontró Recon".

- **Dep**: el `storage` ya existente.
- **Esfuerzo**: XS
- **Señal**: habilitador (sin señal propia).
- **Encaje lab**: universal.
- **Agente**: todos excepto Recon.
- **Notas**: **requisito duro** para que handoff entre agentes sea útil.

### 5.2 `add_finding` (manual)

Permite a un agente añadir un finding que NO venga de una tool de escaneo
— casos de "observación humana" hechas por el LLM. Ej: "esta página tiene
formulario sin CSRF token y se puede enviar desde otro origin con CORS
permisivo → finding manual de tipo 'CSRF + CORS'".

- **Dep**: storage.
- **Esfuerzo**: XS
- **Señal**: permite observaciones cross-tool.
- **Encaje lab**: universal.
- **Agente**: todos.
- **Notas**: riesgo de alucinación LLM → el finding debe ir marcado con
  `tool="manual_llm"` y severity capada a `medium` salvo corroboración.

### 5.3 `request_human_input`

Pausa la ejecución y pide confirmación humana ("¿autorizas lanzar
service_bruteforce contra 10.0.0.5?"). AF expone esto nativamente vía
`with_request_info()` en varios builders.

- **Dep**: AF 1.0 nativo.
- **Esfuerzo**: XS (usar el mecanismo existente).
- **Señal**: N/A (safety).
- **Encaje lab**: universal.
- **Agente**: Creds principalmente (acciones intrusivas).
- **Notas**: útil para tools agresivas. Idea: por defecto activado; se
  desactiva con flag `--autonomous`.

---

## Shortlist FINAL para MVP Fase 2

Actualizada con las decisiones de Fernando (lab ampliado a SMB + HTTPS,
realismo pentest como prioridad, HTML estático puro, autónomo con
`--confirm`):

| # | Tool | Agente | Esfuerzo | Por qué entra |
|---|---|---|---|---|
| 0 | **Ampliar lab** (SMB + HTTPS reverse proxy) | infra | M | Prerequisito para smb_enum y ssl_inspect. |
| 1 | `findings_query` | meta | XS | **Habilitador de handoff.** Imprescindible. |
| 2 | `sqli_probe` | Web | M | Bug clásico, alta señal, visible en Juice Shop y DVWA. |
| 3 | `xss_probe` | Web | S | Barato y lab cubierto. |
| 4 | `secret_finder` | Web | XS | Ratio valor/esfuerzo top. |
| 5 | `jwt_inspector` | Web | S | Juice Shop lo usa, aprendizaje interesante. |
| 6 | `default_creds_tester` | Creds | XS | Quick-win, bajo coste. |
| 7 | `service_bruteforce` | Creds | M | Cubre SSH/FTP/HTTP Basic. Requiere lock-detection. |
| 8 | `banner_vuln_matcher` | Network | M | Valor real chaining tras nmap. |
| 9 | `smb_enum` | Network | M | Lab ahora lo soporta. Dep `impacket`. |
| 10 | `ssl_inspect` | Network | S | Lab ahora tiene HTTPS self-signed. |
| 11 | `report_markdown` | Reporting | S | Cierra el flujo. |
| 12 | `report_html` (estático puro) | Reporting | S | HTML standalone sin JS/CDN, portable. |

Esfuerzo total: **~13-16 jornadas** (con tests e integración). Lab
ampliado suma ~1-2 jornadas extra al principio.

### Opcionales (Tier 2, si queda tiempo o para Fase 3)

- `api_enum` (extensión de `dir_brute`)
- `cors_probe`
- `ssrf_probe` (versión localhost sin OAST)
- `add_finding` (manual LLM, con guardrails)
- `request_human_input` — entra automáticamente con el flag `--confirm` sobre bruteforce.
- `exec_summary_llm`

### Descartadas / pospuestas

- `nuclei_style_runner` — solapa con dir_brute/http_probe y no encaja con el
  énfasis en realismo (ganaría peso si priorizásemos aprendizaje AF).
- `subdomain_enum` — sólo útil fuera del lab.

---

## Cómo mapean las tools a los patrones multi-agente

Volviendo al documento de patterns, así quedaría el reparto con la
shortlist MVP:

### Sobre HandoffBuilder (opción B recomendada)

```
[TriageAgent]    — nmap_scan · http_probe · dir_brute
       │          (ya existen en Fase 1, movidas del ReconAgent)
       │
       ├─→ [WebAgent]
       │      sqli_probe · xss_probe · jwt_inspector
       │      secret_finder · findings_query
       │
       ├─→ [CredsAgent]
       │      default_creds_tester · service_bruteforce
       │      findings_query · request_human_input
       │
       └─→ [NetworkAgent]
              banner_vuln_matcher · findings_query

       ↓ (al terminar, handoff implícito)
[ReportAgent]   — report_markdown · report_html
                   findings_query
```

### Sobre Sequential (opción A fallback)

Si el modelo 8B falla seleccionando la tool `handoff_to_*`:

```
[Recon] → [Web+Creds+Network unificado] → [Report]
```

Un único agente con TODAS las tools de ataque. Menos elegante pero menos
dependiente de routing LLM fino.

---

## Decisiones cerradas (Fernando, abril 2026)

1. **Lab extendido**: SMB (container Samba) + HTTPS (reverse proxy con
   self-signed) → `smb_enum` y `ssl_inspect` dentro del shortlist.
2. **SSRF**: pospuesto a Tier 2 (localhost mode sin OAST).
3. **Reporte HTML**: estático puro, sin JS ni CDN. Portable.
4. **Modo autónomo con `--confirm`**: flag desactivado por defecto; cuando
   se activa, se pide confirmación antes de `service_bruteforce` y
   `smb_enum` (acciones agresivas). Implementado con `request_info` nativo
   de AF, no como tool dedicada.
5. **Énfasis**: realismo pentest. Handoff como patrón base, sin
   experimentos con Magentic en MVP.

Siguiente paso: `docs/fase2/arquitectura.md` con el diseño concreto del
workflow AF 1.0 (quién habla con quién, cómo fluyen los findings, cómo se
renderiza en la UI Rich) y el plan de tareas desglosado.
