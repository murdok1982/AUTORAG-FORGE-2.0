# Benchmarks — AutoRAG-Forge 3.0

Todas las cifras proceden de ejecuciones reales en este entorno. No se declara
escala no medida.

## 1. Entorno

- Linux nativo, 8 vCPU, ~15 GiB RAM, sin GPU dedicada, disco externo.
- Python 3.12, SQLite WAL + FTS5, Qdrant embebido.
- Sin Ollama: embeddings deterministas y respuesta extractiva etiquetada.

## 2. Escalado léxico (BM25 sobre FTS5)

Comando: `cd backend && uv run python tests/performance/bench_scale.py --sizes 1000 10000 50000 100000`

| Chunks | Inserción (s) | BM25 p50 (ms) | BM25 p95 (ms) | DB (MB) | RSS pico (MB) |
|---:|---:|---:|---:|---:|---:|
| 1.000 | 0,13 | 3,2 | 3,67 | 2,3 | 46,4 |
| 10.000 | 0,75 | 20,75 | 23,62 | 18,1 | 54,7 |
| 50.000 | 4,23 | 103,3 | 104,6 | 88,5 | 55,7 |
| 100.000 | 8,90 | 207,1 | 208,6 | 176,5 | 57,1 |

**Límite:** el presupuesto de 200 ms se cruza cerca de 100k chunks. Para >250k
se requiere sharding léxico o un motor externo (T-072), no medido aquí.

## 3. Presupuestos funcionales

| Operación | Objetivo | Límite duro |
|---|---|---|
| Arranque API | < 2,5 s | 5 s |
| Ingesta PDF 50 páginas sin Ollama | < 60 s | 120 s |
| OCR por página (RapidOCR CPU) | < 8 s | 20 s |
| Chunking 1 MB | < 1 s | 3 s |
| BM25 top-40 | < 40 ms | 200 ms |
| Chat extractivo | < 500 ms | 2 s |
| `/system/health` | < 250 ms | 1 s |

## 4. Evaluación RAG (Engine 08)

Métricas deterministas por fórmula, sin juez LLM:

- Recuperación: Recall@K, Precision@K, MRR, nDCG, context precision/recall.
- Generación: answer relevancy, groundedness, faithfulness, citation accuracy,
  citation precision/recall/coverage.
- Claims (3.0): `claim_support_rate`, `claim_partial_rate`,
  `claim_unsupported_rate`.

Cada ejecución persiste dataset, configuración, resultados por consulta,
citas y claims. `GET /evaluation/compare` calcula deltas entre dos ejecuciones.

## 5. Límites declarados

- No se midieron 250k, 500k ni 1M chunks.
- No se midió concurrencia multi-worker sobre Qdrant embebido.
- Sin GPU/VRAM; los perfiles con rerank LLM no se validaron con modelo real.
- El respaldo semántico de claims es léxico; no es una métrica NLI.
