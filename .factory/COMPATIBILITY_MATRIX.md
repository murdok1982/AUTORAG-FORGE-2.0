# COMPATIBILITY MATRIX — AUTORAG-FORGE 2.0 → 3.0

- **Fecha:** 2026-12-02
- **Regla:** cualquier cambio V3 debe declarar aquí su compatibilidad hacia atrás.

## 1. Plataforma

| Componente | Versión soportada | Notas |
|---|---|---|
| Python | `>=3.12,<3.13` | Fijado en `backend/pyproject.toml`; gestionado con `uv` |
| Node.js | LTS local (v20+) | Instalado en `$AUTORAG_NODE_HOME` (ext4), no en el repo |
| SQLite | ≥ 3.35 | Requerido por `RETURNING`; WAL + FTS5 |
| Qdrant (embebido) | cliente `qdrant-client>=1.12,<2` | Índice reconstruible |
| Ollama | API local `/api` | Opcional; degradación explícita |
| SO | Linux nativo | Sin Docker/Kubernetes como dependencia |
| Sistema de archivos | ext4 recomendado | exFAT: venv/Node/node_modules en ext4; limitación documentada |

## 2. Compatibilidad de datos

| Artefacto | Formato | Compatibilidad V3 | Estrategia |
|---|---|---|---|
| `storage/app.db` | SQLite WAL | **Aditiva** | Solo migraciones nuevas; nunca se reescriben las existentes |
| `chunks` | tablas + FTS5 | **Aditiva** | Nuevas columnas con `DEFAULT`/nullable |
| `messages.meta_json` | JSON | **Aditiva** | V3 añade `claims` y `claim_summary`; consumidores antiguos los ignoran |
| `citations_json` | JSON (`Citation`) | **Aditiva** | V3 no elimina campos; `chunk_hash` ya existía |
| `storage/qdrant_db` | colecciones por versión | **Reconstruible** | Cambiar modelo/dimensión crea colección nueva; rollback documentado |
| `storage/library` | copia inmutable SHA-256 | **Estable** | No se reescribe |
| `storage/assets` | figuras por SHA-256 | **Estable** | — |
| Backups | manifiesto SHA-256 | **Compatible** | Restore verifica manifiesto; V3 no rompe backups previos |
| Migraciones aplicadas | `001`–`004` | **Estable** | Ver §3 |

## 3. Cadena de migraciones (checksum por archivo)

| Versión | Archivo | Contenido | Estado |
|---|---|---|---|
| 001 | `001_init.sql` | documentos, chunks, FTS5, jobs, grafo, chat, settings, audit | Estable |
| 002 | `002_entity_merges.sql` | fusiones de entidades auditables | Estable |
| 003 | `003_admin_sessions.sql` | sesiones admin + CSRF | Estable |
| 004 | `004_metric_samples.sql` | histórico de métricas | Estable |
| 005 | `005_artifact_registry.sql` | registro unificado (modelos, parsers, índices, datasets) | Estable (V3) |
| 006 | `006_knowledge_memory.sql` | memoria de conocimiento con procedencia y TTL | Estable (V3) |
| 007 | `007_eval_claims.sql` | claims persistidos por resultado de evaluación | Estable (V3) |
| 008 | `008_temporal_graph.sql` | intervalos de validez en relaciones y claims | Estable (V3) |
| 009+ | *(pendiente V3)* | cifrado/supply chain | Debe ser aditiva y con checksum |

**Invariante:** `app/db/migrate.py` verifica checksum; una migración aplicada no
puede modificarse. Cualquier cambio de esquema V3 requiere un archivo nuevo.

## 4. Contrato API

| Aspecto | Estado | Compatibilidad |
|---|---|---|
| Prefijo | `/api/v1` | Estable |
| Errores | `{"error": {"code", "message", "details"}}` | Estable |
| `POST /api/v1/chat/query` | Respuesta `ChatAnswer.to_dict()` | **Aditiva**: nuevos campos `claims`, `claim_summary` |
| `POST /api/v1/chat/stream` | Eventos `retrieval`, `tokens`, `citations`, `done`, `error` | **Aditiva**: `done` incluye `claims`, `claim_summary` |
| `POST /api/v1/citations/validate` | `items[].valid` | **Endurecido**: ahora verifica hash y páginas (más estricto, no más laxo) |
| Códigos de error | catálogo estable | Sin cambios V3 |
| OpenAPI | expuesto en `/openapi.json` | Regenerado automáticamente |

## 5. Contrato de citas

| Campo | Antes | V3 | Comentario |
|---|---|---|---|
| `citation_id` | `CIT-\d{3}` | `CIT-\d{3}` (entrada acepta 1–6 dígitos, normaliza) | IDs emitidos no cambian |
| `chunk_hash` | opcional | opcional | Sin cambio |
| Marcadores desconocidos | sobrevivían en texto (bug) | **neutralizados** | Cambio de comportamiento correctivo y documentado |
| Fallback sin marcadores | todas las citas | sin cambio | Solo si el modelo no citó nada |

## 6. Frontend

| Aspecto | Estado |
|---|---|
| React 18 + TypeScript estricto | Sin cambios breaking |
| Contrato `ChatResponse` | Campos nuevos opcionales; el frontend tolera su ausencia |
| Persistencia de token | Cookie HttpOnly + CSRF (sin localStorage) |
| Navegadores | Chromium/Firefox/WebKit vía Playwright (Chromium instalado) |

## 7. Matriz de formatos de ingesta

| Formato | Parser | Estado | Degradación |
|---|---|---|---|
| PDF digital | PyMuPDF | Verificado | — |
| PDF escaneado | PyMuPDF + RapidOCR | Verificado (si OCR disponible) | Sin OCR → warning explícito |
| EPUB | ebooklib + BS4 | Verificado | — |
| DOCX | python-docx | Verificado | — |
| TXT | charset-normalizer | Verificado | — |
| Markdown | parser propio | Verificado | — |
| HTML local / CSV / XLSX / PPTX / JSON / XML | **Implementado (V3)** | Detección por contenido y límites | Sin macros ni evaluación de fórmulas |
| Imágenes | OCR/VLM opcional | Parcial | Sin VLM → solo OCR/metadatos |

## 8. Reglas de compatibilidad para V3

1. Toda migración nueva es **aditiva** y con checksum propio.
2. Ningún campo existente de API se elimina ni cambia de tipo; solo se añaden.
3. Las citas emitidas mantienen el formato `CIT-NNN`.
4. Un índice vectorial nuevo no invalida el anterior hasta activación explícita.
5. Un cambio de modelo de embeddings exige reindexación controlada.
6. El frontend debe tolerar campos nuevos ausentes (despliegue desacoplado).
7. Los backups V2 deben poder restaurarse en V3 (migración al abrir).
