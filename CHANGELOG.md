# Changelog — AutoRAG-Forge

Todas las fechas en UTC. El proyecto sigue un versionado semántico local; las
iteraciones V4 no cambian la versión pública `3.0.0` hasta completar el gate de
release.

## [V4 — Hardening verificable] — 2026-12-04

### Seguridad e integridad

- **Citas:** verificación canónica separada en fuente, integridad SHA-256,
  extracto literal, páginas, sección y scope. Hash ausente o malformado se
  rechaza en producción. Se persisten `chunk_hash`, `doc_sha256`,
  `doc_version`, `source` y `verification_json` (migración 009).
- **Claims:** estados `SUPPORTED`, `PARTIALLY_SUPPORTED`, `CONTRADICTED`,
  `INSUFFICIENT_EVIDENCE` y `UNVERIFIED`; segunda evaluación por bigramas;
  detección determinista de contradicción por polaridad y año; umbrales
  configurables; el supervisor bloquea contradicciones.
- **Sandbox:** desactivar el parser aislado exige
  `AUTORAG_ALLOW_UNSAFE_PARSER=true`.
- **Dependencias:** corregido `cross-spawn` crítico; quedan 4 advisories LOW de
  KaTeX aceptadas y documentadas.

### Indexación y resiliencia

- **Reindexación atómica:** swap en una transacción, historial
  `chunk_history`, rollback y poda de generaciones (migración 011).
- **Outbox:** idempotencia por clave, leases, claim atómico, backoff
  exponencial con jitter, `max_attempts`, DLQ y recuperación de leases
  (migración 010).
- **Embeddings:** validación de cardinalidad, dimensión, tipo, NaN, infinito y
  norma; un lote inválido no borra ni escribe el índice anterior; el payload
  incluye modelo, dimensión, versión y digest.

### Frontend

- Tipos de `CitationVerification` y estados canónicos de claims.
- Panel de evidencia muestra citas rechazadas con su `rejection_code` y motivo.

### Documentación

- Nuevos artefactos: `BASELINE_AUDIT.md`, `CURRENT_STATE.md`,
  `TRACEABILITY_MATRIX.md`, `RELEASE_READINESS.md`.
- Actualizados `TASKS.md`, `TECHNICAL_DEBT.md`, `SECURITY_AUDIT.md`,
  `ITERATION_LOG.md`, `README.md` y `docs/API.md`.

### Verificación

| Comprobación | Resultado |
|---|---|
| Backend | 459 passed |
| Frontend | 31 Vitest passed; typecheck, lint y build OK |
| Lint/tipos backend | `ruff` y `mypy` limpios |
| `pip-audit` | 0 vulnerabilidades |
| `npm audit` | 0 critical / 0 high / 4 low |

### Límites declarados

- Cobertura global por debajo del 90 %.
- Benchmarks > 100k chunks no ejecutados.
- NLI real, audio/vídeo y contradicciones temporales semánticas pendientes.
- Release **CONDITIONAL**, solo local/loopback.
