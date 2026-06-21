---
name: feedback-mock-data-only
description: Los targets de prueba solo contienen datos mock/falsos
metadata:
  type: feedback
---
Los sistemas bajo prueba contienen **datos sintéticos/falsos**. No se introducen ni se extraen
datos reales.
**Why:** evita exposición de datos sensibles durante la emulación.
**How to apply:** preparar el lab/preprod con fixtures mock; no apuntar tooling a datos productivos.
Ver [[feedback-scope-allowlist]].
