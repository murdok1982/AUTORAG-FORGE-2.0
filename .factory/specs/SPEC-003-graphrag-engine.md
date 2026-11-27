# SPEC-003 — GraphRAG Intelligence Engine

## Problema
La evidencia de grafo podía incluir relaciones de documentos fuera del scope activo y no había una barrera explícita sobre procedencia.

## Objetivo
GraphRAG con evidencia trazable, entidades resueltas, claims y relaciones tipadas, sin filtrar contenido ajeno al ámbito.

## Estado actual
`IMPLEMENTED` (extracción, resolución, claims, comunidades, centralidad, merge/revert) + `VERIFIED` parcial por suite existente. La expansión GraphRAG ya filtra por `doc_id` del scope.

## Comportamiento esperado
- Entidades normalizadas y resueltas con alias y merge reversible.
- Claims con sujeto/predicado/objeto/polaridad/confianza/procedencia.
- Relaciones con tipo, confianza y `doc_id`; sin evidencia no se presentan como hecho.
- Comunidades, PageRank, betweenness y caminos con límites.

## Requisitos funcionales
1. `_expand_graph` filtra aristas por `doc_id` cuando hay scope.
2. Aristas sin procedencia se omiten bajo scope.
3. Comunidades reconstruibles desde SQLite.
4. Merge/revert auditado.

## Requisitos no funcionales
- Grafos acotados (límite de nodos/aristas en consultas).
- Sin consumo de APIs externas.

## Contratos
`/graph`, `/graph/subgraph`, `/graph/communities`, `/graph/path`, `/graph/centrality`, `/entities`, merge/revert, `/relations`.

## Modelo de datos
`entities`, `entity_aliases`, `entity_mentions`, `relations`, `claims`, `entity_merges`, `communities`, `community_members`.

## Riesgos
- Extracción heurística puede generar relaciones débiles: se marca confianza y no se afirma como hecho.
- Crecimiento del grafo: límites de consulta.

## Pruebas
`tests/integration/test_graph.py`, `tests/unit/test_entity_resolution.py`, `tests/unit/test_graph_extractor.py`, `tests/security/test_scope_isolation.py` (GraphRAG scope).

## Criterios de aceptación
- [x] AC-GRAPH-01 entidades/alias/merge.
- [x] AC-GRAPH-02 claims con procedencia.
- [x] AC-GRAPH-03 comunidades y métricas.
- [x] AC-GRAPH-04 evidencia filtrada por scope.

## Plan de implementación
Auditoría de consultas + filtro de evidencia + pruebas de scope. Evolución temporal/contradicciones avanzadas quedan como `PENDING`.

## Dependencias
SPEC-001.

## Rollback
Desactivar modo `GRAPH_SYNTHESIS`; el grafo se reconstruye desde SQLite (`/maintenance/rebuild-graph`).
