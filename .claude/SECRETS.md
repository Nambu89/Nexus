# SECRETS & .env — Convencion (Nexus)

> Este documento fija la politica de secretos para Nexus, aprendida del bug de
> TaxIA: en TaxIA, client IDs / client secrets / un password en texto plano y
> un email PII acabaron **dentro de strings `Bash(...)` de la allow-list** de
> `settings.local.json`. En Nexus eso esta estructuralmente prohibido.

---

## Reglas (no negociables)

1. **NUNCA commitees un secreto.** Ni en `.env`, ni en `settings.json`, ni en
   `settings.local.json`, ni en una string de comando de la allow-list, ni en
   codigo, ni en un comentario, ni en un test.
2. **Los secretos viven en variables de entorno.** En local: en `.env` (que
   esta gitignored). En CI/CD o despliegue: en el entorno del sistema,
   NUNCA en un fichero del repo.
3. **`.env.example` documenta los NOMBRES**, nunca los valores reales. Valores
   vacios o placeholders inocuos (`http://localhost:11434`). Ver la raiz del
   repo.
4. **Nada de PII en el repo.** Sin emails personales, sin nombres, sin tokens
   de autenticacion, sin credenciales de targets del lab.

---

## Capas de defensa (ya activas)

| Capa | Donde | Que impide |
|------|-------|------------|
| `.gitignore` | raiz | `git add` de `.env`, `.env.*`, `*.pem`, `*.key`, `**/secrets/`, `settings.local.json`. |
| `settings.json` `permissions.deny` | `.claude/settings.json` | `Read`/`Write` de `.env` / `.env.*` (incl. anidados). |
| `bash_gate.py` DENY_RULES | `.claude/hooks/` | escritura a `.env`/ficheros de secretos via redireccion, `echo`, `Set-Content`, `Out-File`. |

---

## Variables canonicas de Nexus

| Variable | Descripcion |
|----------|-------------|
| `OLLAMA_HOST` | URL base del servidor Ollama local (ej. `http://localhost:11434`). |
| `OLLAMA_MODEL` | Modelo principal (ej. `qwen3:8b`). |
| `OLLAMA_MODEL_FALLBACK` | Modelo de reserva si el principal no esta disponible. |
| `NEXUS_DB_PATH` | Ruta a `findings.db` (opcional; el default es la raiz del repo). |
| `NEXUS_LAB_JUICE_SHOP` | URL del target Juice Shop del lab (debe ser `127.0.0.1:3000`). |
| `NEXUS_LAB_DVWA` | URL del target DVWA del lab (debe ser `127.0.0.1:8081`). |
| `NEXUS_LAB_WEBGOAT` | URL del target WebGoat del lab (debe ser `127.0.0.1:8082`). |
| `NEXUS_LAB_DVNA` | URL del target DVNA del lab (debe ser `127.0.0.1:9091`). |

> **Regla dura de lab:** ninguna de estas URLs puede apuntar fuera de
> `127.0.0.1`. El scope allowlist de `src/nexus/config/` las valida en
> tiempo de ejecucion. Ningun secreto va en codigo; la config carga
> las variables del entorno.

---

## Que va en `settings.local.json` (gitignored)

Solo **permisos de maquina**: allow-list por host de `WebFetch`, servidores MCP
habilitados localmente (ej. Playwright), y comandos `Bash(...)` concretos
**que no contengan secretos**. Si un comando necesita un valor de entorno,
ese valor se pasa via variable (`$env:OLLAMA_HOST`), NUNCA literal en la
string del permiso.

---

## Si un secreto se filtra por error

1. **Rota el secreto inmediatamente** (la rotacion, no el borrado del commit,
   es lo que de verdad lo invalida).
2. Purga el historial si es necesario (`git filter-repo` / BFG) — pero asume
   que ya esta comprometido si fue visible en el remoto aunque sea un instante.
3. Revisa que `.gitignore` y los hooks cubrian el caso; si no, refuerzalos.
4. Documenta el incidente en `memory/MEMORY.md` para que no se repita.

---

## Zero-secret en el repo (invariante)

Ejecuta esto antes de cualquier push para confirmar que no hay secretos filtrados:

```bash
# Busca tokens tipicos en el codigo fuente (excluye .env y .gitignore)
grep -rE "(password|secret|token|api_key)\s*=\s*['\"][^'\"]{8,}" src/ tests/ .claude/ --include="*.py" --include="*.md" --include="*.json"
```

Salida esperada: vacia. Cualquier coincidencia es un incidente de seguridad.
