# PERFORMANCE — AUTORAG-FORGE 2.0

## 1. Hardware de referencia
8 vCPU, 15 GiB RAM, sin GPU dedicada, disco SATA/SSD externo, Linux. Las cifras son objetivos medidos en este entorno; con GPU u Ollama los tiempos de IA cambian y se registran aparte.

## 2. Presupuestos
| Operación | Objetivo | Límite duro |
|---|---|---|
| Arranque API (lifespan, migraciones, Qdrant) | < 2.5 s | 5 s |
| Ingesta PDF 50 páginas sin Ollama (parse+chunk+hash embeddings) | < 60 s | 120 s |
| OCR por página escaneada (RapidOCR CPU) | < 8 s | 20 s |
| Chunking 1 MB texto | < 1 s | 3 s |
| BM25 top-40 | < 40 ms | 200 ms |
| Búsqueda vectorial local (10k puntos) | < 120 ms | 300 ms |
| RRF + ensamblado de contexto | < 30 ms | 300 ms |
| Chat sin Ollama (extractivo) | < 500 ms | 2 s |
| Dashboard `/system/health` | < 250 ms | 1 s |
| Grafo 5k nodos (NetworkX rebuild) | < 3 s | 10 s |
| Backup 1 GB | < 30 s | 120 s |

## 3. Memoria y concurrencia
- `MAX_CONCURRENT_JOBS=1`, `MAX_CONCURRENT_LLM_CALLS=1`, `MAX_EMBEDDING_BATCH_SIZE=8` por defecto.
- Perfiles:
  - ECO: batch 4, 1 job, sin rerank, contexto 2048.
  - BALANCED: batch 8, 1 job, rerank si hay modelo, contexto 4096.
  - PERFORMANCE: batch 32, 2 jobs, rerank, contexto 8192 (solo si RAM > 24 GiB o GPU).
  - MANUAL: valores del operador.
- Backpressure: si RAM disponible < 1.5 GiB, se pausa la cola y health reporta `throttled`.
- Sin GPU, `vram_mb=null` y `vram_detectable=false` (se declara la limitación).

## 4. Medición
`backend/tests/performance/test_perf_smoke.py` mide con `time.perf_counter` y `tracemalloc`, marcado `perf`, con umbrales laxos para CI. Los resultados reales se anexan al informe final (`.factory/FINAL_REPORT.md`).

## 5. Escalado
- > 100k chunks: Qdrant en modo servidor local y 2-4 workers.
- > 1 M chunks: sharding por colección temática y SQLite con `mmap_size`.
- Nunca multiproceso sobre Qdrant embebido: el modo servidor es el camino soportado.
