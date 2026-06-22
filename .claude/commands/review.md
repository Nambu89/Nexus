---
name: review
description: Two-stage review sobre el git diff HEAD~1..HEAD. Stage 1 spec-compliance (lee el codigo REAL), Stage 2 code-quality. Findings con severidad+file:line+fix. Veredicto Ready-to-merge. Solo humano/slash.
disable-model-invocation: true
---

# /review — Revision en dos etapas (sobre el diff real)

Revision de codigo en **dos etapas, en orden estricto**, sobre el `git diff`. **Regla de oro**: lee el codigo REAL del diff, NUNCA el reporte del implementador.

## 1. Obtener el diff real

Usa PowerShell para comandos git:

```powershell
git log --oneline -10
git diff --name-only HEAD~1 2>&1
git diff HEAD~1 2>&1
```

Identifica que cambios se introdujeron y revisa el diff completo.

## 2. Stage 1 — Spec compliance (PRIMERO)

¿Se construyo EXACTAMENTE lo pedido, ni mas ni menos? Verifica contra el plan/requisitos:

- Signatures, nombres de fichero, imports correctos.
- Sin stubs ni placeholders (`pass`, `# TODO`, `raise NotImplementedError`).
- Sin scope expandido fuera de lo pedido.
- Decisiones bloqueadas D-NN respetadas.

Si Stage 1 falla, **DETENTE** y reporta `Issues found: file:line` — la calidad sobre codigo spec-incorrecto es esfuerzo perdido.

## 3. Stage 2 — Code quality (solo si Stage 1 pasa)

- Convenciones Python: naming, type hints, docstrings, error handling.
- Sin `print()`/debug residual, sin TODO sin resolver, sin imports sin usar.
- Seguridad: sin secretos hardcodeados, validacion de inputs en el borde, timeouts en llamadas externas.
- Tests: cobertura de casos borde, tests de error handling.
- Caza anti-patrones: `grep -rn "TODO\|FIXME\|print("` sobre los ficheros del diff.

## 4. Findings + veredicto

Cada finding lleva: **severidad** (Critical/Important/Minor) + `file:line` + **fix concreto**. Reconoce primero los puntos fuertes. Termina con:

```
### Assessment
**Ready to merge?** [Yes | No | With fixes]
**Reasoning:** [1-2 frases tecnicas]
```

Si esta limpio, sugiere `/commit`.
