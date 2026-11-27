# SPEC-002 — Hybrid RAG Engine 2.0

## Problema
La fusión RRF era sin pesos, no existía expansión de vecinos y el reranking no estaba blindado contra IDs ajenos al conjunto recuperado.

## Objetivo
Recuperación híbrida configurable, determinista y con expansión contextual que respete el scope.

## Estado actual
`IMPLEMENTED` + `TESTED` (retrieval/fusión); `PARTIAL` en query expansion/rewriting con LLM (no implementado para no añadir latencia ni alucinación; declarado como pendiente).

## Comportamiento esperado
- BM25 + vectorial + Weighted RRF con pesos configurables (`RAG_BM25_WEIGHT`, `RAG_VECTOR_WEIGHT`).
- Reranking solo reordena; no puede añadir chunks.
- Expansión parent-child/vecinos determinista con presupuesto de 6000 tokens y filtro de scope.
- Toggle `RAG_NEIGHBOR_EXPANSION`, `RAG_NEIGHBOR_LIMIT`, `RAG_PARENT_CHILD`.

## Requisitos funcionales
1. `reciprocal_rank_fusion(..., weights=)`.
2. `_expand_neighbors()` consulta `ordinal ± 1` dentro de la misma sección.
3. `_apply_scope()` como barrera final en memoria.
4. Resultado expone `expanded`, `scope_ids`, `warnings`.
5. Fallback léxico con `ESCAPE` y filtro de documento.

## Requisitos no funcionales
- Determinismo (desempate por `chunk_id`).
- Sin llamadas externas obligatorias.
- Coste acotado: máx. 2 chunks semilla y `limit` vecinos.

## Contratos
`RetrievalService.retrieve(question, top_k, candidates, scope, use_rerank, expand_neighbors) -> dict` con `chunks`, `chunk_map`, `docs`, `fused`, `bm25`, `vector`, `coverage`, `expanded`.

## Modelo de datos
Sin cambios; se usan `chunks.ordinal`, `section`, `token_count`, `content_hash`.

## Riesgos
- Expansión excesiva degrada precisión: presupuesto y límite.
- Modelos de embeddings distintos entre colecciones: cubierto por versionado.

## Pruebas
- `tests/unit/test_retrieval_fusion.py`.
- `tests/security/test_scope_isolation.py`.
- `tests/integration/test_rag.py` (flujo real con citas).

## Criterios de aceptación
- [x] AC-RAG-01 orden determinista con pesos.
- [x] AC-RAG-02 peso 0 desactiva una fuente.
- [x] AC-RAG-03 vecinos fuera de scope descartados.
- [x] AC-RAG-04 rerank no añade IDs ajenos.
- [ ] AC-RAG-05 query rewriting con LLM (pendiente, no simulado).

## Plan de implementación
1. Extender RRF con pesos.
2. Añadir expansión y presupuesto.
3. Blindar rerank y scope.
4. Pruebas unitarias/adversariales.

## Dependencias
SPEC-001 (scope).

## Rollback
`RAG_NEIGHBOR_EXPANSION=false`, pesos 1.0/1.0; código reversible.
