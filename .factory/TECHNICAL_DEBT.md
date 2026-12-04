# TECHNICAL DEBT REGISTER — AUTORAG-FORGE 3.0

- **Fecha:** 2026-12-02
- **Criterio:** solo se registra deuda evidenciada por código, pruebas o medición.
- **Prioridad:** P0 bloquea release · P1 afecta corrección/seguridad · P2 calidad/escala.

| ID | Deuda | Evidencia | Impacto | Prioridad | Fase de pago |
|---|---|---|---|---|---|
| TD-01 | Referencias `Verification Test` de `SPEC.md` no resolubles | 28/43 referencias no encontraban archivo/función | Estados SDD no auditables | P0 | 1 |
| TD-02 | Cobertura global 86 % (< 90 %) | `pytest --cov=app` | Riesgo de regresión | P1 | 1–14 |
| TD-03 | `app/rag/citations.py` al 83 % (58 % baseline) | coverage V3 | Integridad de citas crítica | P1 | Parcialmente pagada |
| TD-04 | Ausencia de Query Planner adaptativo | `RagService` usa una combinación fija | No hay justificación por consulta | P1 | 3 |
| TD-05 | Nivel 3 de claims es léxico, no NLI | `claims.py` `method=lexical_overlap` | Respaldo semántico aproximado | P1 (declarado) | 2/5 |
| TD-06 | No hay reranker cross-encoder local real | `llm/rerank.py` heurístico o LLM | Ranking subóptimo | P2 | 3 |
| TD-07 | Sin memoria de conocimiento con procedencia/caducidad | No existe módulo | No hay aprendizaje controlado | P1 | 8 |
| TD-08 | Sin registro unificado de modelos/índices | Solo versión de colección | Rollback de modelo no centralizado | P2 | 10 |
| TD-09 | Formatos HTML/CSV/XLSX/PPTX/JSON/XML no soportados | `parsers/registry.py` | Cobertura documental incompleta | P1 | 1 |
| TD-10 | Sandbox sin aislamiento de red por namespace | `test_parser_sandbox.py`; sin Docker | Superficie residual | P2 | 9 |
| TD-11 | KaTeX 0.11–0.18 advisory LOW | `npm audit` | Prototype pollution acotado por sanitize | P2 | 9 |
| TD-12 | Un solo proceso; sin métricas para separar worker | `MAX_CONCURRENT_JOBS=1` | Escala limitada | P2 | 11/14 |
| TD-13 | BM25 FTS5 lineal a ~100k chunks | Benchmark p95 ~209 ms | >250k requiere sharding | P2 | 11 |
| TD-14 | Sin cifrado en reposo | `storage/` en claro | Confidencialidad local | P2 | 9 |
| TD-15 | Sin SBOM ni build reproducible | No hay pipeline | Supply chain parcial | P2 | 9 |
| TD-16 | Sin pruebas de conversaciones y degradación Ollama dedicadas | Archivos citados en SPEC inexistentes | AC no verificables | P1 | 1 |
| TD-17 | Frontend sin Evidence Explorer/Agent Monitor/Benchmark UI | Vistas actuales: 7 | Gap con V3 | P2 | 11 |
| TD-18 | Sin SDK Python tipado | Solo HTTP | Integración local limitada | P2 | 14 |
| TD-19 | Multimodal VLM sin corpus verificable en este entorno | Ruta opcional existe | No demostrable localmente | Declarado | 6 |
| TD-20 | Sin claves de idempotencia explícitas en ingesta | Dedup por SHA-256 | Reintentos ya cubiertos por hash | P2 | 14 |
| TD-21 | `app/api/ws.py` cobertura 28 % | coverage | Ruta poco usada | P2 | 14 |
| TD-22 | `app/backup/cli.py` cobertura 0 % | coverage | CLI operativa sin tests | P2 | 14 |
| TD-23 | `app/ingestion/parser_worker.py` cobertura 0 % | coverage | Se prueba indirectamente vía sandbox | P2 | 14 |
| TD-24 | `app/pipeline/watcher.py` cobertura 26 % | coverage | Watcher no probado en profundidad | P2 | 14 |
| TD-25 | Cita sin hash podía validarse; sin contrato de rechazo ni scope | `citations.py` previo | Integridad de evidencia | P0 | **Pagada (V4-001)** |
| TD-26 | Reindexación destructiva de chunks | `runner.py` previo | Pérdida temporal de generación | P0 | **Pagada (V4-004)** |
| TD-27 | Outbox sin leases, backoff ni DLQ | `indexing.py` previo | Reintentos sin control | P0 | **Pagada (V4-005)** |
| TD-28 | Sandbox desactivable sin confirmación | `config.py` previo | Parsing inseguro silencioso | P0 | **Pagada (V4-007)** |
| TD-29 | Validación de embeddings incompleta | `embeddings.py` previo | Vectores corruptos/parciales | P1 | **Pagada (V4-006)** |
| TD-30 | Claims sin estados canónicos ni segunda evaluación | `claims.py` previo | Respaldo semántico opaco | P1 | **Pagada parcialmente (V4-002)** |
| TD-31 | IDs `AC-39..AC-43` duplicados en SPEC | `SPEC.md` | Trazabilidad ambigua | P1 | Planificada (V4-009) |
| TD-32 | `TASKS.md` con estados contradictorios y referencias inexistentes | 82 `[x]` vs `Estado: [ ]`; 13 archivos ausentes | Gobernanza SDD | P1 | Planificada (V4-009) |
| TD-33 | Cobertura global 85 % (< 90 %) | coverage 2026-12-04 | Riesgo de regresión | P1 | V4-010 |
| TD-34 | Benchmarks > 100k chunks no medidos | `docs/BENCHMARKS.md` | Escalabilidad no demostrada | P2 | V4-011 |
| TD-35 | Sin NLI/cross-encoder local real | `claims.py`, `rerank.py` | Respaldo semántico aproximado | P2 | Declarado |
| TD-36 | Sin ingesta de audio/vídeo | `ingestion/parsers/*` | Multimodal incompleto | P2 | Declarado |

## Deudas pagadas en la iteración V4

| ID | Evidencia de pago |
|---|---|
| TD-25 | `verify_citation`, `CitationVerificationResult`, migración 009 y 23 pruebas |
| TD-26 | `replace_document` transaccional, `chunk_history`, rollback y 4 pruebas |
| TD-27 | `claim` con leases, backoff con jitter, DLQ y 6 pruebas |
| TD-28 | `AUTORAG_ALLOW_UNSAFE_PARSER` + prueba de configuración |
| TD-29 | `vector/validation.py`, validación por lote y 10 pruebas |
| TD-30 | `support_status`, contradicción, segunda evaluación y 5 pruebas |

## Reglas de pago

1. Cada pago de deuda crea una tarea atómica en `TASKS.md` con criterio de
   verificación ejecutable.
2. No se cierra una deuda P0/P1 sin prueba automatizada que la cubra.
3. No se reduce un umbral para “pasar”; se registra la brecha.
