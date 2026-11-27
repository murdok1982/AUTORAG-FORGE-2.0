# DECISIONS — Architecture Decision Records

## ADR-001 — Python 3.12 gestionado con `uv`
**Contexto:** el sistema tiene Python 3.14.10; varias ruedas (onnxruntime, algunas deps de Qdrant/OCR) no publican binarios para 3.14.
**Decisión:** fijar `requires-python = ">=3.12,<3.13"` y usar el intérprete 3.12 ya disponible vía `uv`.
**Consecuencia:** reproducibilidad y compatibilidad binaria; `uv sync` crea `.venv` aislado.

## ADR-002 — SQLite con repositorios explícitos (sin ORM)
**Contexto:** se permite SQLAlchemy 2.x o repositorios explícitos. El dominio es intensivo en SQL (FTS5, colas con leases, reconciliación).
**Decisión:** `sqlite3` + repositorios tipados + migraciones SQL versionadas.
**Consecuencia:** control total de transacciones y rendimiento; menos magia; tests directos. Se pierde autogeneración de modelos (no necesaria).

## ADR-003 — PyMuPDF como parser PDF primario; Docling opcional
**Contexto:** Docling exige >2 GB de dependencias (torch) y es muy lento sin GPU. PyMuPDF es nativo, rápido y conserva texto, imágenes, tablas y estructura.
**Decisión:** PyMuPDF implementado; `DoclingParser` se usa automáticamente si `docling` está instalado y `AUTORAG_PDF_ENGINE=docling`. `pymupdf4llm` opcional para Markdown.
**Consecuencia:** ingesta funcional y rápida en hardware modesto; se documenta la diferencia de calidad y cómo activar Docling.

## ADR-004 — Un único proceso propietario de Qdrant embebido
**Contexto:** Qdrant local no soporta escritores concurrentes multiproceso.
**Decisión:** uvicorn con 1 worker; jobs y reconciliación como tareas asyncio del mismo proceso; scripts fuerzan `--workers 1`.
**Consecuencia:** simplicidad y consistencia; escalado vía Qdrant server documentado.

## ADR-005 — Embeddings con degradación determinista
**Contexto:** Ollama no está instalado en el entorno de referencia y no puede asumirse.
**Decisión:** `OllamaEmbedder` (bge-m3/nomic) cuando está disponible; si no, `HashingEmbedder` determinista (char n-gramas 3-5, 512 dims, L2) etiquetado `hash-fallback-v1`. El índice guarda modelo y dimensión; el health y cada respuesta indican el motor usado.
**Consecuencia:** el sistema funciona sin IA generativa, con calidad semántica inferior y declarada; al instalar Ollama se reindexa a una colección versionada.

## ADR-006 — Respuesta extractiva cuando no hay LLM
**Contexto:** no se permite simular respuestas de un LLM.
**Decisión:** si Ollama no responde, `ExtractiveAnswerer` selecciona y ordena oraciones de los chunks recuperados, las cita y etiqueta `answer_engine="extractive_fallback"`, mostrando limitaciones. No inventa contenido.
**Consecuencia:** utilidad real sin modelo; transparencia total.

## ADR-007 — GraphRAG con extractor LLM + heurístico
**Decisión:** con Ollama se usa extracción JSON validada por Pydantic; sin Ollama, un extractor heurístico (frases capitalizadas, acrónimos, patrones causales/contradicción, co-ocurrencia) genera entidades/relaciones/claims con confianza menor y `extractor_model="heuristic-v1"`.
**Consecuencia:** grafo real y útil sin LLM; calidad declarada y regenerable al activar Ollama.

## ADR-008 — Sin autenticación multiusuario
**Contexto:** aplicación local monooperador; añadir cuentas aumenta superficie sin requisito.
**Decisión:** perímetro loopback + token admin opcional. Documentado en SPEC §2 y SECURITY_MODEL.
**Consecuencia:** despliegue simple; no apto para exposición en red sin proxy autenticado.

## ADR-009 — Frontend estático servido por FastAPI en producción
**Decisión:** Vite construye `frontend/dist`; FastAPI lo sirve con fallback SPA y cabeceras CSP. En desarrollo, Vite proxy `/api`.
**Consecuencia:** un solo puerto en operación; sin CORS en producción.

## ADR-010 — Node local en `tools/node`
**Contexto:** no hay Node instalado y no hay sudo.
**Decisión:** `scripts/install.sh` descarga Node LTS oficial a `tools/node` si `node` no existe; `PATH` se ajusta en scripts/Makefile.
**Consecuencia:** instalación reproducible sin privilegios.

## ADR-011 — Migraciones SQL propias
**Decisión:** runner lee `migrations/*.sql` ordenados, aplica en transacción y registra en `schema_migrations` con checksum.
**Consecuencia:** sin dependencia de Alembic; control total de FTS5 y triggers.

## ADR-012 — Backup con API SQLite + snapshot Qdrant
**Decisión:** `sqlite3.Connection.backup()` para consistencia WAL; Qdrant se snapshottea con la colección en modo lectura lógica (sin escrituras durante el backup, mutex del contenedor); manifiesto SHA-256 de cada artefacto. Restore solo a directorio aislado.
**Consecuencia:** backups consistentes y verificables; el servicio pausa la cola durante el snapshot.
