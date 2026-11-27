# SPEC-006 — Evaluation Engine 2.0

## Problema
La evaluación cubría retrieval y accuracy de citas, pero no context/generation/citation precision-recall-coverage, y no había métricas deterministas de grounding.

## Objetivo
Ampliar el laboratorio con métricas verificables por fórmula, sin jueces LLM simulados ni puntuaciones inventadas.

## Estado actual
`IMPLEMENTED` + `TESTED`. La evaluación con LLM real (`generate_answers=true`) depende de Ollama y no se ejecuta en CI sin modelo.

## Comportamiento esperado
- Retrieval: Recall@K, Precision@K, MRR, nDCG.
- Context: context precision/recall/relevance.
- Generation (heurística léxica declarada): answer relevancy, groundedness, faithfulness.
- Citations: accuracy, precision, recall, coverage.
- Datasets validados contra chunks existentes; máx. 200 consultas.
- Comparación reproducible almacenada en `evaluations`/`eval_results`.

## Requisitos funcionales
1. `evaluate_retrieval` añade context precision/recall.
2. `evaluate_generation` calcula 7 métricas deterministas.
3. Runner persiste métricas por consulta y agregados.
4. La UI muestra resultados reales; si no hay evaluación, estado vacío.

## Requisitos no funcionales
- Determinismo y ausencia de red.
- Documentar que faithfulness/groundedness son heurísticas, no veredictos semánticos.

## Contratos
`POST /evaluation/run`, `POST /evaluation/validate`, `GET /evaluation/{id}`; dataset `{query, relevant_chunk_ids[]}`.

## Modelo de datos
`evaluations`, `eval_results` (sin cambios de esquema).

## Riesgos
- Métricas léxicas pueden sobreestimar respuestas que copian contexto.
- Requiere dataset etiquetado humano para conclusiones fuertes.

## Pruebas
`tests/unit/test_metrics.py` (16 casos), `tests/integration/test_evaluation.py`.

## Criterios de aceptación
- [x] AC-EVAL-01 métricas de retrieval correctas.
- [x] AC-EVAL-02 métricas de contexto/citas correctas.
- [x] AC-EVAL-03 ejecución persistida y agregada.
- [x] AC-EVAL-04 dataset inválido rechazado.
- [ ] AC-EVAL-05 juez semántico LLM (no implementado; no se simula).

## Plan de implementación
Fórmulas + runner + pruebas + UI (ya existente).

## Dependencias
SPEC-002.

## Rollback
Las métricas son aditivas; el runner conserva el esquema.
