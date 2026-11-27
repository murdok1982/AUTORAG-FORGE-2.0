# INFORME FINAL — AUTORAG-FORGE 2.0

- **Fecha:** 2026-11-27
- **Versión:** 2.0.0
- **Repositorio:** <https://github.com/murdok1982/AUTORAG-FORGE-2.0>
- **Modo de ejecución verificado:** Linux nativo, 8 vCPU, 15 GiB RAM, sin GPU, sin Ollama instalado, volumen exFAT.
- **Estado:** `READY` con limitaciones de hardware/modelo declaradas.

---

## 1. Resumen ejecutivo

AutoRAG-Forge 2.0 está implementado como una plataforma local de inteligencia documental: ingesta persistente de seis formatos, indexación híbrida (SQLite/FTS5 + Qdrant), grafo de conocimiento con procedencia, RAG con citas verificables, análisis de contradicciones, evaluación RAG, frontend de siete vistas y backup/restore probado.

**Evidencia global:**

- **182 tests backend PASS**, 0 fallos, cobertura **82%** (6 052 statements).
- **13 tests frontend Vitest PASS**.
- **1 flujo E2E Playwright PASS** (ingesta → biblioteca → visor → chat con citas → grafo → índice → control).
- `ruff` y `mypy` limpios; `tsc --noEmit` y ESLint limpios; build de producción OK.
- `pip-audit`: **0 vulnerabilidades**. `npm audit`: **0 high / 0 critical**, 4 low aceptadas.
- Rendimiento medido: PDF de 3 páginas procesado en **0.42 s**; BM25 p95 **1.48 ms**; RAG extractivo p95 **15.37 ms**.
- Backup consistente + restore aislado verificado con documentos, chunks y grafo.

**Limitación principal:** el entorno de referencia no tiene Ollama ni GPU. El sistema opera en modo `hash-512-v1` + respuesta extractiva, declarado en health y en cada respuesta. Los clientes, versionado y reindexado a Ollama están implementados y probados.

---

## 2. Arquitectura implementada

Monolito modular con seis motores y un único proceso propietario de Qdrant embebido.

```text
Frontend React 18 + TS + Vite + Tailwind + Cytoscape
        │ REST / SSE / WS
        ▼
FastAPI /api/v1  (CSP, CORS, rate limit, Host, token admin)
        │
ServiceContainer ── IngestionService · RagService · EvaluationService · BackupService · Worker
        │
        ├── SQLite WAL + FTS5  (fuente de verdad)
        ├── Qdrant local       (índice reconstruible, colecciones versionadas)
        ├── NetworkX           (representación de análisis reconstruible)
        └── Ollama localhost   (chat / embeddings / VLM, opcional)
```

- Contratos tipados en `app/contracts.py`; routers sin lógica de motor.
- Cola SQLite con leases, heartbeats, checkpoints, DLQ y cancelación.
- Outbox transaccional para consistencia SQLite↔Qdrant.
- Versionado de parser, chunking, embeddings y colección (`index_versions`).
- Degradación real y declarada si falta Ollama, OCR, VLM, Qdrant o reranker.

Detalle: [`.factory/ARCHITECTURE.md`](ARCHITECTURE.md), [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md), [`.factory/DECISIONS.md`](DECISIONS.md).

---

## 3. Módulos terminados

| Módulo | Estado | Evidencia |
|---|---|---|
| Ingestión (6 formatos + OCR + assets) | ✅ | `tests/e2e/test_formats.py` (7 casos) |
| Validación y seguridad de archivos | ✅ | `tests/security/test_file_security.py` (8) |
| Chunking semántico con procedencia | ✅ | `tests/unit/test_chunking.py` (8) |
| Indexación SQLite/FTS5 + Qdrant + outbox | ✅ | `tests/integration/test_indexing.py` (6) |
| Cola persistente, leases, DLQ, reanudación | ✅ | `tests/integration/test_queue.py` (6) |
| Grafo, resolución, comunidades, crosslinks | ✅ | `test_graph.py`, `test_entity_resolution.py`, `test_crosslink.py` |
| RAG híbrido, GraphRAG, contradicciones, SSE | ✅ | `test_rag.py`, `test_chat_stream.py` |
| Citas verificables / anti-manipulación | ✅ | `test_citations.py`, `test_citation_tampering.py` |
| Evaluación RAG y benchmarks | ✅ | `test_metrics.py`, `test_evaluation.py` |
| Frontend 7 vistas + detalle | ✅ | Vitest + Playwright E2E |
| Backup/restore y operaciones | ✅ | `test_backup.py`, `doctor.sh`, scripts |
| Seguridad y auditoría | ✅ | `tests/security/*`, `SECURITY_AUDIT.md` |

---

## 4. Funcionalidades verificadas

1. Importar PDF digital, PDF escaneado (OCR), EPUB, DOCX, TXT y Markdown.
2. Detectar duplicados por SHA-256 y conservar copia inmutable.
3. Rechazar path traversal, ZIP bomb, XXE, magic bytes incorrectos y tamaño excesivo.
4. Reanudar un job interrumpido sin repetir etapas completadas.
5. Recuperar leases vencidos, reintentar y enviar a DLQ tras el límite.
6. Cancelar de forma cooperativa.
7. Buscar con BM25, búsqueda vectorial y fusión RRF determinista.
8. Consultar con GraphRAG y expandir entidades 1–2 saltos.
9. Analizar contradicciones/matizaciones con evidencia A/B.
10. Generar respuestas con citas `CIT-XXX` revalidadas.
11. Detectar y descartar citas manipuladas o inventadas.
12. Persistir conversaciones, mensajes y citas.
13. Emitir SSE con `retrieval`, `tokens`, `citations`, `done`.
14. Construir entidades, relaciones, claims y comunidades persistentes.
15. Fusionar entidades y revertir la fusión con restauración de procedencia.
16. Generar resúmenes ejecutivos/capítulo, glosario, temas y dossier.
17. Ejecutar benchmarks con métricas reproducibles y comparables.
18. Exportar diagnósticos ZIP sin secretos.
19. Crear backups consistentes y restaurarlos en directorio aislado.
20. Operar sin Ollama y sin VLM, declarando la degradación.
21. Visualizar grafo, biblioteca, visor, chat, índice maestro, evaluación y control.
22. Servir el frontend compilado desde FastAPI con CSP.

---

## 5. Dependencias instaladas (verificadas)

**Backend (Python 3.12.16, venv `uv`):**

| Paquete | Versión |
|---|---|
| fastapi | 0.165.0 |
| uvicorn | 0.54.0 |
| pydantic | 2.14.4 |
| qdrant-client | 1.20.0 |
| pymupdf | 1.28.2 |
| rapidocr-onnxruntime | 1.4.4 |
| networkx | 3.7 |
| pillow | 13.0.0 |
| numpy | 2.5.5 |
| ebooklib | 0.21 |
| python-docx | 1.2.0 |
| watchdog | 6.0.0 |
| httpx | 0.29.0 |
| pytest | 9.2.0 |
| ruff | 0.17.6 |
| mypy | 1.20.2 |

**Frontend:** React 18, TypeScript 5.6, Vite 7.3.8, Tailwind 3.4, TanStack Query 5, React Router 7.18.7, Cytoscape 3.30, react-markdown 9, remark-gfm/math, rehype-katex/sanitize, KaTeX, Vitest 5.1.2, Playwright 1.49, Node v26.13.1.

Sin Docker, sin contenedores, sin APIs comerciales de IA, sin telemetría.

---

## 6. Modelos locales detectados

```json
{
  "ollama": { "available": false, "base_url": "http://127.0.0.1:9" },
  "installed": [],
  "active_embeddings": {
    "version": "hash-512-v1",
    "backend": "hash",
    "dim": 512,
    "fallback": true
  },
  "ocr": "rapidocr-onnxruntime 1.4.4",
  "vlm": "no disponible",
  "reranker": "heurístico de cobertura"
}
```

- `qwen2.5:14b`, `bge-m3`, `qwen2.5vl:7b` y `BAAI/bge-reranker-v2-m3` están configurados como preferentes y se descubren dinámicamente si se instalan.
- No se presupone ningún modelo; el health y la UI muestran el estado real.
- Con Ollama instalado: `Descubrir` → seleccionar → guardar → reindexar embeddings.

---

## 7. Resultados de tests

```text
$ cd backend && uv run pytest -q
........................................................................ [ 39%]
........................................................................ [ 79%]
......................................                                   [100%]
182 passed, 1 warning in 28.41s

$ uv run ruff check app tests
All checks passed!

$ uv run mypy app
Success: no issues found in 84 source files

$ bash scripts/frontend.sh typecheck
> tsc --noEmit          # sin errores
$ bash scripts/frontend.sh lint
> eslint . --max-warnings=0   # sin errores
$ bash scripts/frontend.sh test
Test Files  4 passed (4)
     Tests  13 passed (13)
$ bash scripts/frontend.sh build
✓ built in 5.42s
$ bash scripts/frontend.sh e2e
✓ 1 e2e/flow.spec.ts › flujo completo (4.3s)
1 passed
```

---

## 8. Cobertura de código

```text
TOTAL   6052 statements   1072 missed   82%
```

Mayor cobertura en motores críticos: chunking 98%, runner 93%, recursos 94%, rate limit 93%, schemas 91%, parsers 76–80%, grafo/RAG 80–88%.

`pytest --cov=app --cov-report=term` ejecutado el 2026-11-27 con 182 tests.

---

## 9. Resultados de seguridad

```text
$ uv run pip-audit
No known vulnerabilities found

$ npm audit --audit-level=high
# 0 critical, 0 high; 4 low (remark-math / katex ReDoS)
```

| ID | Severidad | Estado |
|---|---|---|
| SEC-AUD-001 tinypool/vitest RCE | HIGH | Corregido → vitest 5.1.2 |
| SEC-AUD-002 Pillow CVEs | HIGH | Corregido → 13.0.0 |
| SEC-AUD-003 react-router open redirect | MEDIUM | Corregido → 7.18.7 |
| SEC-AUD-004 pytest PYSEC | MEDIUM | Corregido → 9.2.0 |
| SEC-AUD-005 ReDoS plugins Markdown | LOW | Aceptado (local/saneado) |
| SEC-AUD-006 parser PDF nativo | INFO | Aceptado (usuario sin privilegios) |

Pruebas adversariales PASS: path traversal, magic bytes, ZIP bomb, XXE, prompt injection, FTS injection, citas manipuladas, Host externo, CORS, CSP, rate limit, token admin, uploads concurrentes, fuga de logs, backup manipulado, restore traversal, XSS en Markdown.

**Veredicto:** 0 CRITICAL / 0 HIGH. `Ready for Production Delivery: APPROVED` (local, loopback, monooperador). Detalle: [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md) y [`docs/SECURITY.md`](../docs/SECURITY.md).

---

## 10. Resultados de rendimiento

Medición real en el entorno de referencia (8 vCPU, 15 GiB RAM, sin GPU, exFAT):

| Operación | Mediana | p95 | Máximo |
|---|---:|---:|---:|
| Ingesta PDF 3 páginas (pipeline completo, hash) | 0.42 s | — | — |
| BM25 (top-40) | 1.10 ms | 1.48 ms | 2.58 ms |
| Búsqueda vectorial + embedding de consulta | 0.60 ms | 0.99 ms | 1.66 ms |
| RRF con 1 000 candidatos | 0.14 ms | 0.31 ms | 0.61 ms |
| Consulta RAG extractiva | 14.75 ms | 15.37 ms | 16.28 ms |
| `/system/health` | 12.29 ms | 12.91 ms | 13.20 ms |

Umbrales de `tests/performance/test_perf_smoke.py`: ingesta < 120 s, BM25 < 200 ms, vector < 300 ms, RAG < 3 s, memoria pico < 800 MB. Todos PASS.

Con Ollama, la latencia de generación depende del modelo y del hardware; no se presentan cifras inventadas.

---

## 11. Estado de SQLite y Qdrant

- `storage/app.db`: WAL, foreign keys, `integrity_check=ok`.
- Migraciones aplicadas: `001_init`, `002_entity_merges`.
- FTS5 sincronizado por triggers.
- Qdrant local operativo en `storage/qdrant_db`; colección `chunks_hash-512-v1`; puntos deterministas UUIDv5.
- Outbox sin pendientes tras el pipeline; reconciliación verificada.
- Colecciones versionadas por modelo/dimensión; activación y rollback probados.

```text
GET /api/v1/system/integrity
{
  "database": "ok",
  "chunks_sqlite": N,
  "chunks_fts": N,
  "chunks_qdrant": N,
  "documents_ready_without_chunks": 0,
  "outbox": {"pending_total": 0},
  "consistent": true
}
```

---

## 12. Backup y restauración

- `POST /maintenance/backup`: pausa la cola, `sqlite3.backup()`, checkpoint, `journal_mode=DELETE` en la copia, library/assets, snapshot Qdrant JSONL, manifiesto SHA-256, verificación.
- `POST /maintenance/restore`: solo en `storage/backups/restore/<nombre>`; valida hashes e integridad; reproduce documentos/chunks/grafo; informe `restore-report.json`.
- Pruebas: `tests/integration/test_backup.py` (5 casos): manifiesto, verificación, restore aislado, rechazo de traversal, detección de archivo manipulado.
- Resultado real: `verified: true`, `sqlite_integrity: ok`, documentos/chunks coinciden con el manifiesto, `vector_points > 0`.
- Limitación: los vectores se restauran como snapshot lógico; se reconstruyen con reindexado.

---

## 13. Limitaciones conocidas

1. **Sin Ollama/GPU en el entorno de referencia.** Modo hash + extractivo; declarado en health, UI y respuestas.
2. **VRAM no detectable** sin `nvidia-smi`; perfiles CPU y `vram_detectable=false`.
3. **exFAT** no soporta symlinks ni permisos POSIX; venv/Node/node_modules en ext4 y limitación documentada.
4. **Sin cifrado en reposo**; se recomienda LUKS/ext4 para datos sensibles.
5. **Docling no instalado**; PyMuPDF es el parser primario (ADR-003).
6. **Restauración de vectores** vía snapshot lógico + reindexado.
7. **Un solo proceso** para Qdrant embebido; escalado a Qdrant server documentado.
8. **No multiusuario**; no exponer en red sin proxy autenticado.
9. **4 vulnerabilidades LOW** en plugins Markdown (ReDoS local), aceptadas y documentadas.

Ninguna de estas limitaciones se oculta: están en health, README, SECURITY_AUDIT y esta sección.

---

## 14. Instrucciones de instalación

```bash
git clone https://github.com/murdok1982/AUTORAG-FORGE-2.0.git
cd AUTORAG-FORGE-2.0
make install
```

`make install`:

1. Comprueba `uv` (instalación: `curl -LsSf https://astral.sh/uv/install.sh | sh`).
2. Crea `storage/` e `inbox/`.
3. Copia `.env.example` → `.env`.
4. `uv sync` con Python 3.12.
5. Instala Node LTS local si falta.
6. Instala y compila el frontend.
7. Ejecuta `doctor.sh`.

Opcional (recomendado para IA generativa):

```bash
ollama pull bge-m3
ollama pull qwen2.5:14b
```

Detalle y resolución de problemas: [`docs/INSTALLATION.md`](../docs/INSTALLATION.md).

---

## 15. Instrucciones de arranque

```bash
./scripts/start.sh     # API + frontend en http://127.0.0.1:8000
./scripts/status.sh    # estado de motores
./scripts/stop.sh      # parada limpia
```

Desarrollo:

```bash
make dev             # API con recarga
make frontend-dev    # Vite en 127.0.0.1:5173 (proxy /api)
```

Comprobación rápida:

```bash
curl -s http://127.0.0.1:8000/api/v1/system/health | jq
```

---

## 16. Instrucciones de mantenimiento

```bash
./scripts/doctor.sh --json          # diagnóstico
./scripts/backup.sh                 # backup consistente + verificación
./scripts/restore.sh <backup_id>    # restore aislado
./scripts/update.sh                 # actualización + build + verificación
./scripts/uninstall.sh [--purge-data --yes]
```

Desde **Control → Mantenimiento**: reconciliar índices, reindexar corpus, reconstruir grafo, compactar SQLite, exportar diagnósticos. Antes de cambiar embeddings, crear backup y reindexar. Nunca ejecutar dos procesos sobre el mismo `storage/qdrant_db`.

Operación detallada: [`docs/OPERATIONS.md`](../docs/OPERATIONS.md).

---

## 17. Publicación

- Remoto: `https://github.com/murdok1982/AUTORAG-FORGE-2.0`
- Comando ejecutado: `git push -u origin main`
- Resultado real: `* [new branch] main -> main` y rama `main` configurada para rastrear `origin/main`.
- El repositorio incluye código, contratos `.factory/`, documentación, capturas y scripts; **excluye** `storage/`, `inbox/`, `.env`, modelos y documentos de usuario.
- Verificación: `git ls-remote origin main` devuelve el commit de `main`.

---

## 18. Conclusión

La plataforma cumple la Definition of Done funcional y verificable para un entorno local monooperador, con la salvedad explícita de las capacidades dependientes de Ollama/GPU que el hardware de referencia no ofrece. No se han inventado métricas ni verificaciones: cada afirmación de este informe tiene un comando, un test o una salida real asociada.

**AutoRAG-Forge 2.0 — soberanía documental con evidencia trazable.**
