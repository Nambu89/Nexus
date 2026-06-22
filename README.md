# Nexus

Plataforma personal de **adversary emulation** y security testing orquestada
por agentes de IA. Ataca aplicaciones deliberadamente vulnerables y
copias-lab de mis propias aplicaciones, todo en una red Docker aislada.

**Estado:** Fase 1 cerrada — tool wrappers normalizados + ReconAgent + persistencia SQLite + UI live.

## Líneas rojas (importantes y permanentes)

Este proyecto es un **laboratorio personal de aprendizaje**. Las herramientas
que integra son potentes y su mal uso es ilegal. Por eso:

1. Los targets viven en una red Docker marcada como `internal: true`. No tienen salida a internet.
2. Los puertos publicados hacen `bind` explícito a `127.0.0.1` del host — nadie externo puede alcanzarlos.
3. No se usa contra sistemas en producción.
4. No se usa contra sistemas con usuarios reales.
5. Los datos de las apps-lab son siempre sintéticos.
6. Las herramientas de phishing (SET/Gophish, cuando se integren) apuntan sólo a MailHog local.
7. Las herramientas de stress/DoS (Slowloris/HULK/GoldenEye) sólo se ejecutan contra targets del lab.

## Requisitos (Windows nativo)

- **Python 3.12+**
- **Docker Desktop** para Windows
- **Ollama** para Windows — [ollama.com/download](https://ollama.com/download)
- **nmap** en el PATH — instalar con `choco install nmap` o descargar de [nmap.org](https://nmap.org/download.html)

## Instalación paso a paso (PowerShell)

```powershell
# 1. Clonar / situarse en la carpeta del proyecto
cd "C:\ruta\a\Nexus"

# 2. Crear y activar virtualenv
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Actualizar pip
python -m pip install --upgrade pip

# 4. Instalar el proyecto en modo editable
pip install -e .
# Si agent-framework-ollama no se encuentra (está como pre-release),
# reintentar con:
#   pip install --pre agent-framework-ollama
#   pip install -e .

# 5. Copiar .env y ajustarlo
Copy-Item .env.example .env

# 6. Pull de los modelos Ollama (puede tardar)
# Primary: Qwen3 8B, con capability `tools` nativa en el registro de Ollama.
ollama pull qwen3:8b
# Fallback: Llama 3.1 8B abliterated con tag `tools`, cuantización iq3_s
# (~4 GB, uncensored, útil para fases 4-5 de AI Red Teaming).
ollama pull mannix/llama3.1-8b-abliterated:tools-iq3_s

# 7. Levantar el lab de targets
.\lab.ps1 up

# 8. Verificar que los targets responden
Invoke-WebRequest -Uri http://127.0.0.1:3000 -UseBasicParsing | Select-Object StatusCode
Invoke-WebRequest -Uri http://127.0.0.1:8081 -UseBasicParsing | Select-Object StatusCode
Invoke-WebRequest -Uri http://127.0.0.1:8082/WebGoat -UseBasicParsing | Select-Object StatusCode
Invoke-WebRequest -Uri http://127.0.0.1:9091 -UseBasicParsing | Select-Object StatusCode

# 9. Smoke test de tool-calling (opcional pero recomendado)
pytest tests/test_smoke_models.py -v

# 10. Ejecutar el ReconAgent hello-world
nexus hello

# 11. Ejecutar el ReconAgent completo (UI live con panel Rich)
nexus recon -t http://127.0.0.1:3000

# 12. Consultar findings persistidos en la DB
nexus findings list
nexus findings list --severity high
nexus findings list --target http://127.0.0.1:3000 --limit 20
```

## Comandos disponibles

```powershell
nexus version              # versión
nexus config               # muestra configuración cargada
nexus hello                # hello-world contra Juice Shop
nexus hello -t http://127.0.0.1:8081 -m qwen3:8b
nexus smoke-models         # prueba ambos modelos
nexus recon                # ReconAgent completo (nmap → http_probe → dir_brute) con UI live
nexus recon -t http://127.0.0.1:8081 -m qwen3:8b
nexus findings list        # lista findings persistidos
nexus findings list -s critical -t http://x -n 50
nexus findings clear       # vacía la tabla (pide confirmación)
nexus findings clear --yes # sin confirmación
```

Y para el lab:

```powershell
.\lab.ps1 up        # levanta el lab
.\lab.ps1 down      # para el lab
.\lab.ps1 status    # estado
.\lab.ps1 logs      # logs en tiempo real
.\lab.ps1 logs juice-shop
.\lab.ps1 reset     # reinicio completo
```

## Herramientas y findings

Cada tool es un wrapper de dos capas:

- `core.py` — función pura `target → list[Finding]` sin side effects.
- `tool.py` — decorador `@tool` del Agent Framework; ejecuta `core`, persiste a SQLite y devuelve al LLM un JSON agregado (`by_severity`) en lugar de la lista cruda.

Tools actuales (Fase 1):

| Tool              | Qué hace                                                              |
|-------------------|-----------------------------------------------------------------------|
| `nmap_quick_scan` | nmap `-T4 -F` sobre un host, normaliza puertos abiertos a findings.   |
| `http_probe`      | httpx sync: headers de seguridad, fingerprint de tecnología, cookies. |
| `dir_brute`       | Fuzz de ~100 rutas sensibles (.env, .git, backups, admin, shells...). |

Las severidades las asigna **código determinista** (no el LLM). Ejemplos:

- `200` sobre `.env` / `.git/config` / `webshell.php` → `critical`.
- `200` sobre `/admin` / `phpmyadmin` → `high`.
- `401` o `403` sobre endpoint sensible → `low` (confirmación de existencia).
- Falta de `Content-Security-Policy` o `Referrer-Policy` → `low`.

Ver `src/nexus/tools/*/rules.py` para las reglas completas.

> **Ojo — falsos positivos en SPAs:** apps Single-Page (Juice Shop, React/Angular/Vue servidas por Node) devuelven `200` a cualquier ruta desconocida porque delegan el routing al cliente. `dir_brute` verá decenas de "archivos sensibles expuestos" que realmente no existen. Mitigación pendiente (Fase 2): comparar Content-Length o body hash contra una ruta basura para detectar catch-alls.

### Persistencia (SQLite)

Los findings se guardan en `findings.db` en la raíz del proyecto (ruta configurable con `NEXUS_DB_PATH`). Cada tool persiste al terminar; no hay buffer intermedio.

Consultas desde CLI:

```powershell
nexus findings list                             # todos, más recientes primero
nexus findings list -s critical                 # filtra por severidad
nexus findings list -t http://127.0.0.1:3000    # filtra por target exacto
nexus findings list -s high -t http://x -n 20   # combinable
nexus findings clear                            # vacía la DB (con confirmación)
```

> **Nota sobre `--target`:** el match es **exacto** (`==`). Cada tool guarda el target con formato ligeramente distinto (`http://x:3000/` vs `http://x:3000` vs `x:3000`), así que un filtro por URL puede devolver menos filas de las esperadas. Pendiente de normalizar en Fase 2.

## Estructura del proyecto

```
Nexus/
├── pyproject.toml
├── docker-compose.yml        # targets vulnerables (red interna)
├── lab.ps1                   # gestor del lab en PowerShell
├── .env.example
├── findings.db               # SQLite auto-creado al primer persist
├── src/
│   └── nexus/
│       ├── __main__.py       # CLI Typer: version, config, hello, recon, findings
│       ├── config.py
│       ├── models/
│       │   └── finding.py    # modelo común de findings
│       ├── storage/          # persistencia SQLAlchemy Core 2.0
│       │   ├── schema.py
│       │   └── repo.py
│       ├── agents/
│       │   ├── hello_world.py
│       │   └── recon.py      # ReconAgent (chainea las 3 tools)
│       ├── tools/
│       │   ├── nmap/         # nmap_quick_scan
│       │   ├── http_probe/   # headers + fingerprint + cookies
│       │   └── dir_brute/    # fuzz de rutas sensibles (wordlist embebida)
│       └── ui/
│           └── live.py       # panel Rich con tool calls, severidades y texto
└── tests/                    # 80+ tests pytest
    ├── test_smoke_models.py
    ├── test_nmap*.py
    ├── test_http_probe.py
    ├── test_dir_brute.py
    ├── test_recon_agent.py
    ├── test_storage*.py
    ├── test_ui_live.py
    └── test_cli.py
```

## Roadmap

- [x] **Fase 0** — Lab base
- [x] **Fase 1** — Tool wrappers normalizados + ReconAgent + UI live + persistencia SQLite
- [ ] **Fase 2** — Agentes AppSec (Recon, Dast, Sast, Sca, ...)
- [ ] **Fase 3** — ReporterAgent + PDF (OWASP Top 10 Web/API/LLM)
- [ ] **Fase 4** — Aprendizaje manual con Burp/ZAP en paralelo
- [ ] **Fase 5** — AI Red Teaming con PyRIT/Garak
- [ ] **Fase 6** — Copias-lab de apps propias (Impuestify, GuardIA)
