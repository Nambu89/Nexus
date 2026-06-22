---
name: commit
description: Solo PM — git status -> git add -> conventional commit + Co-Authored-By -> actualiza claude-progress.txt -> git log -1 --stat. Unico comando que puede hacer push (con aprobacion humana). Solo humano/slash.
disable-model-invocation: true
---

# /commit — Crear commit (solo el PM/usuario integra)

Runbook de integracion. **Solo el PM (con aprobacion humana) commitea.** Los especialistas hacen el trabajo, lo verifican y lo reportan; NO commitean.

**IMPORTANTE**: usa la herramienta PowerShell (no Bash) para todos los comandos git en este proyecto.

## 1. Revisar el estado real

```powershell
git status --short
git diff --stat
```

Lee el diff real para entender QUE cambio (no te fies del recuerdo).

## 2. Stagear

```powershell
git add .claude/
```

Stagea los ficheros relevantes por nombre (no `-A` a ciegas). Si hay ficheros que NO deben entrar (secretos, `.env`, artefactos locales), exclúyelos explicitamente y avisa al usuario.

## 3. Componer mensaje conventional-commit

Basado en el diff REAL, usa el tipo correcto: `feat` / `fix` / `docs` / `style` / `refactor` / `test` / `chore`. Subject imperativo y conciso; body solo si el "por que" no es obvio.

Termina SIEMPRE el mensaje con una linea en blanco y luego:

```
Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>
```

## 4. Verificar antes de commitear

Asegurate de que la suite pasa (si aplica al cambio):

```powershell
pytest -q 2>&1 | Select-Object -Last 10
ruff check . 2>&1 | Select-Object -Last 5
```

Si esta en rojo, NO commitees: reporta y arregla primero.

## 5. Commit + log + progreso

```powershell
git commit -m "feat(scope): descripcion imperativa`n`nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

Anade una linea a `claude-progress.txt` con fecha ISO y el resumen del commit, y muestra:

```powershell
git log -1 --stat
```

## 6. Push (solo con aprobacion explicita)

**Nunca** hagas `push`, `merge`, `tag` ni `publish` sin que el usuario lo pida explicitamente. Si el usuario lo pide:

```powershell
git push
```
