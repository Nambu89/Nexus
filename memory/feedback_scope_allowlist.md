---
name: feedback-scope-allowlist
description: Pentest solo contra targets en allowlist de test/preprod
metadata:
  type: feedback
---
Las pruebas de pentesting se ejecutan **solo** contra el lab Docker (`127.0.0.1`:3000/8081/8082/9091)
o entornos de preproducción explícitamente allowlisted. Nunca contra producción ni usuarios reales.
**Why:** seguridad/legalidad; el objetivo es emulación adversaria controlada.
**How to apply:** todo agente/tool valida el target contra la allowlist antes de actuar; en Task 2
esto se vuelve código (policy-gateway). Ver [[feedback-mock-data-only]], [[feedback-hitl-exploit]].
