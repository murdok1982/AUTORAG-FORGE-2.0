# SPEC-007 — Performance

## Problema
Faltaba evidencia reproducible del escalado del índice léxico más allá de un smoke test.

## Objetivo
Medir con hardware real ingest/index/BM25 a 1k, 10k, 50k y 100k chunks, documentar límites y evitar umbrales arbitrarios.

## Estado actual
`MEASURED` (benchmark real ejecutado). `PARTIAL`: no se midió 1M chunks ni concurrencia multi-worker.

## Comportamiento esperado
- Benchmark reproducible: `backend/tests/performance/bench_scale.py`.
- Resultados registrados en `.factory/PERFORMANCE.md` con CPU/RAM/disco.
- Límites declarados: BM25 es lineal con el número de coincidencias FTS.

## Requisitos funcionales
1. Script parametrizable por tamaños.
2. Mide inserción, p50/p95/max BM25, tamaño DB y RSS pico.
3. No usa datos de producción.
4. Resultado JSON.

## Requisitos no funcionales
- Ejecutable sin red y sin Ollama.
- No altera `storage/` real (usa tempdir).

## Contratos
CLI: `uv run python tests/performance/bench_scale.py --sizes 1000 10000 50000 100000`.

## Modelo de datos
Temporal; no toca la BD real.

## Riesgos
- FTS5 bm25 ordena todas las coincidencias: a 100k chunks p95 ≈ 209 ms; a millones requiere motor léxico externo o sharding.
- Los embeddings/Qdrant tienen su propio coste no cubierto aquí.

## Pruebas
`tests/performance/test_perf_smoke.py` (suite) + benchmark manual reproducible.

## Criterios de aceptación
- [x] AC-PERF-01 cifras reales a 4 escalas.
- [x] AC-PERF-02 límite documentado.
- [ ] AC-PERF-03 1M chunks / multi-worker (fuera del hardware de referencia).

## Plan de implementación
Script + ejecución + documentación.

## Dependencias
Ninguna.

## Rollback
Eliminar script; no afecta runtime.
