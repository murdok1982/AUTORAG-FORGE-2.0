# TRACEABILITY MATRIX — AUTORAG-FORGE 3.0

- **Fecha:** 2026-12-04
- **Regla:** cada requisito debe apuntar a código real, prueba real y estado
  verificado. Las filas con `PENDIENTE` no pueden considerarse cerradas.
- **Estados:** `VERIFIED` (prueba ejecutada + inspección), `TESTED` (prueba
  existe, pendiente de ejecución propia), `IMPLEMENTED`, `PARTIAL`, `MISSING`,
  `BLOCKED`.

| REQ | AC (SPEC) | Implementación real | Prueba citada | Estado |
|---|---|---|---|---|
| REQ-01 ingesta | AC-01 PDF digital | `ingestion/parsers/pdf.py` | `tests/unit/test_parsers.py::test_pdf_digital` | TESTED |
| REQ-01 ingesta | AC-02 OCR | `ingestion/ocr.py` | `tests/e2e/test_formats.py::test_scanned_pdf_ocr` | TESTED |
| REQ-01 ingesta | AC-03 EPUB/DOCX/TXT/MD | `ingestion/parsers/documents.py` | `tests/e2e/test_formats.py::test_formats_pipeline` | TESTED |
| REQ-01 ingesta | AC-04 dedup | `ingestion/service.py` | `tests/integration/test_ingestion.py::test_duplicate_detection` | TESTED |
| REQ-01 ingesta | AC-05 traversal | `core/security.py::safe_join` | `tests/security/test_file_security.py` | TESTED |
| REQ-01 ingesta | AC-06 tamaño/ZIP | `core/security.py` | `tests/security/test_file_security.py` | TESTED |
| REQ-02 indexación | AC-07 outbox/reconciliación | `db/repositories/indexing.py`, `pipeline/indexing.py` | `test_indexing.py` + `tests/unit/test_outbox_resilience.py` | VERIFIED (leases, backoff, DLQ) |
| REQ-02 indexación | AC-08 versionado/rollback | `vector/store.py`, `IndexVersionRepository` | `test_indexing.py::test_index_version_activation_and_rollback` | TESTED |
| REQ-02 indexación | AC-09 reindex idempotente | `pipeline/runner.py::_stage_chunk`, `chunks.py` | `test_chunk_generations.py`, `test_reindex_generations.py` | VERIFIED (swap atómico) |
| REQ-03 cola | AC-10 reanudación | `pipeline/runner.py`, `db/repositories/jobs.py` | `test_queue.py::test_resume_after_crash_skips_completed_stages` | TESTED |
| REQ-03 cola | AC-11 leases/DLQ | `db/repositories/jobs.py` | `test_queue.py::test_lease_recovery_and_dlq` | TESTED |
| REQ-03 cola | AC-12 cancelación | `pipeline/runner.py` | `test_queue.py::test_cooperative_cancellation` | TESTED |
| REQ-04 IA local | AC-13 degradación Ollama | `llm/ollama.py`, `rag/answer.py` | `test_ollama_degradation.py` | TESTED |
| REQ-04 IA local | AC-14 modelo inválido | `api/routes/settings.py` | `test_settings.py::test_patch_model_rejected_without_ollama` | TESTED |
| REQ-05 grafo | AC-15 procedencia | `graph/*` | `test_graph.py::test_graph_provenance_is_preserved` | TESTED |
| REQ-05 grafo | AC-16 API/filtros | `api/routes/graph.py` | `test_graph.py::test_graph_api_nodes_edges_and_filters` | TESTED |
| REQ-05 grafo | AC-17 contradicciones | `graph/analysis.py` | `test_insights.py::test_cross_analysis_detects_contradiction` | TESTED |
| REQ-05 grafo | AC-18 merges | `graph/resolver.py` | `tests/unit/test_entity_resolution.py` | TESTED |
| REQ-06 RAG | AC-19 BM25 | `db/repositories/chunks.py` | `test_rag.py::test_bm25_returns_relevant_chunk` | TESTED |
| REQ-06 RAG | AC-20 vector | `vector/store.py` | `test_rag.py::test_vector_search_returns_neighbours` | TESTED |
| REQ-06 RAG | AC-21 RRF | `rag/retrieval.py` | `tests/unit/test_rrf.py` | TESTED |
| REQ-06 RAG | AC-22 citas | `rag/citations.py` | `test_citation_verification.py`, `test_citation_provenance.py` | VERIFIED |
| REQ-06 RAG | AC-23 citas falsas | `rag/citations.py` | `test_citation_tampering.py`, `test_citation_parity.py` | VERIFIED (hash obligatorio) |
| REQ-06 RAG | AC-24 SSE | `rag/service.py`, `api/routes/chat.py` | `test_chat_stream.py` | TESTED |
| REQ-06 RAG | AC-25 GraphRAG | `rag/service.py` | `test_rag.py::test_graph_synthesis_expands_entities` | TESTED |
| REQ-06 RAG | AC-26 sin evidencia | `rag/answer.py` | `tests/unit/test_answer_guard.py` | TESTED |
| REQ-06 RAG | AC-27 conversaciones | `db/repositories/chat.py` | `test_conversations.py` | TESTED |
| REQ-06 RAG | AC-39 claims | `rag/claims.py` | `test_claims.py`, `test_claim_support.py` | VERIFIED con límite léxico declarado |
| REQ-06 RAG | AC-40 planner | `rag/planner.py` | `test_planner.py`, `test_planner_api.py` | TESTED |
| REQ-06 RAG | AC-42 registry | `db/repositories/registry.py` | `test_registry.py` | TESTED |
| REQ-06 RAG | AC-43 memoria | `db/repositories/memory.py` | `test_memory.py` | TESTED |
| REQ-07 evaluación | AC-28 métricas | `evaluation/metrics.py` | `tests/unit/test_metrics.py` | TESTED |
| REQ-07 evaluación | AC-29 benchmark | `evaluation/runner.py` | `test_evaluation.py` | TESTED |
| REQ-08 API/UI | AC-30 OpenAPI | `api/*` | `test_api_contract.py` | TESTED |
| REQ-08 API/UI | AC-31 dashboard | `frontend/src/features/dashboard` | `dashboard.test.tsx` | TESTED |
| REQ-08 API/UI | AC-32 build/tsc | `frontend` | `npm run typecheck && lint && build` | PENDIENTE (propia) |
| REQ-08 API/UI | AC-33 E2E | `frontend/e2e/flow.spec.ts` | `npx playwright test` | PENDIENTE (propia) |
| REQ-08 API/UI | AC-44 evidencia UI | `ChatPage.tsx`, `lib/claims.ts` | `claims.test.ts` | TESTED |
| REQ-09 seguridad | AC-34 prompt injection | `rag/schemas.py`, `answer.py` | `test_prompt_injection.py` | TESTED |
| REQ-09 seguridad | AC-35 XSS | `frontend/src/lib/sanitize.ts` | `sanitize.test.ts`, `Markdown.test.tsx` | TESTED |
| REQ-09 seguridad | AC-36 SSRF | `core/net.py` | `test_ssrf.py` | TESTED |
| REQ-09 seguridad | AC-37 rate limit | `security/rate_limit.py` | `test_http_hardening.py` | TESTED |
| REQ-09 seguridad | AC-38 logs | `core/logging.py` | `test_log_redaction.py` | TESTED |
| REQ-10 backup | AC-39 backup | `backup/service.py` | `test_backup.py::test_backup_manifest_and_verification` | TESTED (ID duplicado) |
| REQ-10 backup | AC-40 restore | `backup/service.py` | `test_backup.py::test_restore_isolated_reproduces_data` | TESTED (ID duplicado) |
| REQ-10 ops | AC-41 doctor | `scripts/doctor.sh` | comando shell | TESTED (ID duplicado) |
| REQ-11 rendimiento | AC-42 umbrales | `tests/performance/test_perf_smoke.py` | pytest perf | TESTED (ID duplicado) |
| REQ-11 rendimiento | AC-43 suite | suite completa | `pytest -q` | VERIFIED (459 PASS) |

## Brechas de trazabilidad

- IDs `AC-39..AC-43` duplicados en `SPEC.md` (claims vs backup, planner vs
  restore, structured formats vs doctor, registry vs perf, memory vs suite).
- `TASKS.md` cita archivos que no existen; una tarea no puede considerarse
  verificable si su comando apunta a un archivo inexistente.
- No existe una matriz previa que separe `IMPLEMENTED`, `TESTED` y `VERIFIED`.
  Este documento corrige esa ausencia y debe actualizarse por iteración.
