# SPEC-008 — Observability

## Problema
El centro de control mostraba estado instantáneo, sin histórico local ni una vista agregada de la postura de seguridad.

## Objetivo
Histórico acotado de métricas y endpoint de seguridad, sin secretos ni contenido documental.

## Estado actual
`IMPLEMENTED` + `TESTED`.

## Comportamiento esperado
- `/system/dashboard` registra una muestra como máximo cada 30 s.
- `/system/history?limit=N` devuelve hasta 1000 muestras (retención 5000).
- `/system/security` expone rate limit, sesiones, bind y sandbox.
- `/system/export-diagnostics` incluye `history.json` y `security.json` redactados.

## Requisitos funcionales
1. Tabla `metric_samples` con índice temporal.
2. Poda automática a 5000 filas.
3. Métricas: documentos, chunks, jobs, Qdrant/Ollama, outbox, RAM/disco/load/VRAM.
4. Frontend “Postura de seguridad” con estados loading/error/vacío.

## Requisitos no funcionales
- Sin tokens, prompts, textos de documentos ni rutas sensibles.
- Coste despreciable (una escritura cada 30 s).

## Contratos
`GET /system/history`, `GET /system/security`.

## Modelo de datos
`metric_samples(id, captured_at, metrics_json)`.

## Riesgos
- El histórico es por proceso/BD local; no sustituye monitorización externa.
- `maybe_record` usa última fila: suficiente para un solo operador.

## Pruebas
`tests/integration/test_insights.py::test_observability_history_records_aggregates`, `tests/security/test_sessions.py::test_rate_limiter_metrics_endpoint`.

## Criterios de aceptación
- [x] AC-OBS-01 histórico persistido y acotado.
- [x] AC-OBS-02 export sin secretos.
- [x] AC-OBS-03 UI con estados completos.

## Plan de implementación
Migración 004 + repositorio + endpoints + UI + tests.

## Dependencias
SPEC-001.

## Rollback
Migración aditiva; desactivar llamada en dashboard y eliminar tabla si se desea.
