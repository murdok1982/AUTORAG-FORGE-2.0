# PROJECT SPECIFICATION (SINGLE SOURCE OF TRUTH)

- **Project Name:** AutoRAG-Forge 2.0 — Local Knowledge Intelligence Platform
- **Status:** `IN_PROGRESS`
- **Target Stack:** Python 3.12 + FastAPI + SQLite/FTS5 + Qdrant local + Ollama · React 18 + TypeScript + Vite + Tailwind + Cytoscape
- **Last Updated By:** `@architect`
- **Operating mode:** aplicación local monooperador, bind `127.0.0.1`.

---

## 1. SCOPE & BOUNDARIES

### 1.1 In-Scope (Entregables Obligatorios)
- Ingesta persistente y reanudable de PDF digital, PDF escaneado (OCR), EPUB, DOCX, TXT y Markdown.
- Indexación híbrida: SQLite + FTS5 (BM25) + Qdrant local + embeddings locales (Ollama o fallback determinista real).
- Grafo de conocimiento persistente: entidades, relaciones tipadas, claims, resolución de entidades, comunidades, puentes.
- RAG híbrido con RRF, reranking opcional, GraphRAG, análisis de contradicciones, consultas con scope y citas verificables.
- Motor de evaluación RAG (Recall@K, Precision@K, MRR, nDCG, calidad de citas) reproducible.
- Orquestador: cola SQLite con leases, heartbeats, checkpoints, dead-letter, cancelación, recuperación y watcher de inbox.
- Frontend profesional de 7 vistas conectado exclusivamente a la API real.
- Backup/restore consistentes (SQLite online backup, snapshots Qdrant, documentos y assets) con restauración aislada verificada.
- Seguridad by design: validación de archivos, anti path traversal, anti zip bomb, prompt-injection defense, CSP, rate limit, SSRF bloqueado, redacción de logs.
- Scripts nativos Linux de instalación, arranque, parada, estado, diagnóstico, backup, restore, update y uninstall.

### 1.2 Out-of-Scope (Exclusiones Explícitas)
- Docker, Kubernetes, contenedores.
- APIs comerciales de IA, telemetría, autenticación multiusuario/OAuth.
- Fine-tuning de modelos, edición colaborativa, aplicación móvil nativa.
- Formatos no listados (la arquitectura queda preparada vía registro de parsers).

---

## 2. USER ROLES & ACCESS MATRIX

Aplicación local monooperador. No hay cuentas remotas; el perímetro de seguridad es el loopback.

| Role | Description | Auth Required | Allowed Resources / Actions |
| :--- | :--- | :--- | :--- |
| `operator` | Usuario local en la misma máquina | No (loopback) | Lectura, ingesta, chat, grafo, evaluación |
| `admin` | Operador con token configurado | `X-API-Token` = `AUTORAG_API_TOKEN` si está definido | Settings, mantenimiento, backup, borrado, reindexación |
| `remote` | Cualquier origen no-loopback | Bloqueado por middleware | Ninguno |

- Si `AUTORAG_API_TOKEN` está vacío, los endpoints admin solo aceptan peticiones desde `127.0.0.1`/`::1`.
- Nunca se exponen endpoints de filesystem arbitrario.

---

## 3. FUNCTIONAL REQUIREMENTS & ACCEPTANCE CRITERIA

> **Regla para `@qa-verifier`:** Ningún `AC-XX` puede marcarse `[x]` sin un test automatizado o comando de verificación ejecutado con éxito.

### Feature 1: Ingesta documental (`ENGINE 01`)
- **REQ-01:** Importar PDF/EPUB/DOCX/TXT/MD con validación de magic bytes, SHA-256, deduplicación, copia inmutable y pipeline de 9 etapas.
  - [ ] **AC-01:** **Dado** un PDF digital, **cuando** se envía a `POST /api/v1/ingestion/upload`, **entonces** el documento termina `READY` con chunks y páginas > 0.
    - *Verification Test:* `backend/tests/e2e/test_formats.py::test_pdf_digital`
  - [ ] **AC-02:** **Dado** un PDF escaneado sin capa de texto, **cuando** se ingiere con OCR habilitado, **entonces** se extrae texto OCR con confianza registrada.
    - *Verification Test:* `backend/tests/e2e/test_formats.py::test_pdf_scanned_ocr`
  - [ ] **AC-03:** EPUB, DOCX, TXT y Markdown se ingieren preservando metadatos y estructura (título/encabezados).
    - *Verification Test:* `backend/tests/e2e/test_formats.py::test_epub_docx_txt_md`
  - [ ] **AC-04:** Reimportar el mismo archivo no crea duplicados: responde `duplicate=true` y referencia el doc existente.
    - *Verification Test:* `backend/tests/integration/test_ingestion.py::test_duplicate_detection`
  - [ ] **AC-05:** Un nombre con `../` o ruta absoluta se rechaza sin escribir fuera de `storage/`.
    - *Verification Test:* `backend/tests/security/test_file_security.py::test_path_traversal`
  - [ ] **AC-06:** Archivo > `MAX_FILE_SIZE_MB` o ratio de compresión anómalo se rechaza con `413`/`422` controlado.
    - *Verification Test:* `backend/tests/security/test_file_security.py::test_zip_bomb_and_size`

### Feature 2: Persistencia e indexación (`ENGINE 02`)
- **REQ-02:** SQLite WAL + FTS5 y Qdrant local consistentes mediante patrón Outbox y reconciliación.
  - [ ] **AC-07:** Todo chunk insertado en Qdrant existe en SQLite y FTS5; la reconciliación detecta y corrige desajustes.
    - *Verification Test:* `backend/tests/integration/test_indexing.py::test_outbox_reconciliation`
  - [ ] **AC-08:** Cambiar el modelo/dimensión de embeddings crea una colección versionada nueva y permite rollback sin pérdida.
    - *Verification Test:* `backend/tests/integration/test_indexing.py::test_collection_versioning`
  - [ ] **AC-09:** Reindexar un documento reemplaza sus vectores sin duplicar puntos.
    - *Verification Test:* `backend/tests/integration/test_indexing.py::test_reindex_idempotent`

### Feature 3: Cola y resiliencia (`ENGINE 06`)
- **REQ-03:** Cola SQLite persistente con leases, heartbeats, checkpoints, reintentos y DLQ.
  - [ ] **AC-10:** Un job interrumpido a mitad de pipeline se reanuda desde el último checkpoint tras reiniciar el worker.
    - *Verification Test:* `backend/tests/integration/test_queue.py::test_resume_after_crash`
  - [ ] **AC-11:** Leases vencidos se recuperan; tras `JOB_RETRY_LIMIT` el job pasa a DLQ con error registrado.
    - *Verification Test:* `backend/tests/integration/test_queue.py::test_lease_recovery_and_dlq`
  - [ ] **AC-12:** Cancelación cooperativa detiene el pipeline en el siguiente checkpoint y marca `CANCELLED`.
    - *Verification Test:* `backend/tests/integration/test_queue.py::test_cancellation`

### Feature 4: IA local (`ENGINE 05 base` + recursos)
- **REQ-04:** Cliente Ollama asíncrono con descubrimiento, timeouts, reintentos/backoff, cancelación y métricas; degradación real declarada.
  - [ ] **AC-13:** Sin Ollama, `/api/v1/system/health` reporta `ollama: unavailable` y el sistema sigue operativo con embeddings fallback y respuesta extractiva etiquetada.
    - *Verification Test:* `backend/tests/integration/test_ollama_degradation.py::test_offline_degradation`
  - [ ] **AC-14:** Seleccionar un modelo inexistente devuelve `422` con lista de modelos válidos; nunca cambia de modelo en silencio.
    - *Verification Test:* `backend/tests/integration/test_settings.py::test_invalid_model_rejected`

### Feature 5: Grafo y análisis cruzado (`ENGINE 03`)
- **REQ-05:** Extracción de entidades, relaciones y claims con evidencia; resolución auditables; comunidades; cross-linking; contradicciones.
  - [ ] **AC-15:** Cada entidad/relación/claim conserva `doc_id`, `chunk_id`, página, excerpt y confianza.
    - *Verification Test:* `backend/tests/integration/test_graph.py::test_provenance`
  - [ ] **AC-16:** El grafo expone nodos/aristas persistentes filtrables y comunidades calculadas.
    - *Verification Test:* `backend/tests/integration/test_graph.py::test_graph_api`
  - [ ] **AC-17:** El análisis cruzado clasifica coincidencia/refuerzo/ampliación/matización/contradicción/insuficiente y adjunta evidencia de ambos documentos.
    - *Verification Test:* `backend/tests/integration/test_insights.py::test_cross_analysis`
  - [ ] **AC-18:** La fusión de entidades exige similitud + contexto y queda registrada en `entity_merges` con posibilidad de deshacer.
    - *Verification Test:* `backend/tests/unit/test_entity_resolution.py`

### Feature 6: RAG y reasoning (`ENGINE 04`)
- **REQ-06:** Modos HYBRID, GRAPH_SYNTHESIS, CONTRADICTIONS y SCOPED con citas verificables y streaming.
  - [ ] **AC-19:** BM25 devuelve el chunk relevante para una consulta léxica conocida.
    - *Verification Test:* `backend/tests/integration/test_rag.py::test_bm25`
  - [ ] **AC-20:** La búsqueda vectorial devuelve vecinos semánticos del chunk esperado.
    - *Verification Test:* `backend/tests/integration/test_rag.py::test_vector_search`
  - [ ] **AC-21:** RRF fusiona ambas listas con `k=60` y orden determinista.
    - *Verification Test:* `backend/tests/unit/test_rrf.py`
  - [ ] **AC-22:** Toda respuesta incluye citas con `doc_id`, `chunk_id`, páginas y excerpt existente en BD.
    - *Verification Test:* `backend/tests/integration/test_rag.py::test_citations_valid`
  - [ ] **AC-23:** Citas inventadas o manipuladas se detectan y eliminan; se reporta `invalid_citations`.
    - *Verification Test:* `backend/tests/security/test_citation_tampering.py`
  - [ ] **AC-24:** El endpoint SSE emite eventos `retrieval`, `tokens`, `citations`, `done`/`error` con contrato estable.
    - *Verification Test:* `backend/tests/integration/test_chat_stream.py`
  - [ ] **AC-25:** GraphRAG recupera evidencia conectada por entidades y limita la expansión a 2 saltos.
    - *Verification Test:* `backend/tests/integration/test_rag.py::test_graph_synthesis`
  - [ ] **AC-26:** Sin evidencia suficiente responde explícitamente que no hay información, sin inventar.
    - *Verification Test:* `backend/tests/unit/test_answer_guard.py`
  - [ ] **AC-27:** Las conversaciones y mensajes persisten y pueden recuperarse por ID.
    - *Verification Test:* `backend/tests/integration/test_conversations.py`

### Feature 7: Evaluación (`ENGINE 05`)
- **REQ-07:** Laboratorio con datasets, métricas de recuperación/generación y benchmarks repetibles.
  - [ ] **AC-28:** Recall@K, Precision@K, MRR y nDCG se calculan con valores verificables por fórmula.
    - *Verification Test:* `backend/tests/unit/test_metrics.py`
  - [ ] **AC-29:** Un benchmark completo sobre dataset sintético se ejecuta, persiste y puede compararse entre ejecuciones.
    - *Verification Test:* `backend/tests/integration/test_evaluation.py`

### Feature 8: API y frontend
- **REQ-08:** API REST `/api/v1` documentada y frontend de 7 vistas con estados completos.
  - [ ] **AC-30:** OpenAPI válido, errores uniformes, paginación y 404 consistente para IDs inexistentes.
    - *Verification Test:* `backend/tests/integration/test_api_contract.py`
  - [ ] **AC-31:** Dashboard consume métricas reales (documentos, entidades, jobs, recursos).
    - *Verification Test:* `frontend/src/features/dashboard/__tests__/dashboard.test.tsx`
  - [ ] **AC-32:** `tsc --noEmit`, ESLint y build de producción pasan sin errores; todas las rutas renderizan con API mockeada y estados loading/empty/error.
    - *Verification Test:* `cd frontend && npm run typecheck && npm run lint && npm run build && npx vitest run`
  - [ ] **AC-33:** E2E Playwright: ingesta vía UI, biblioteca muestra documento, chat muestra citas y grafo renderiza nodos.
    - *Verification Test:* `cd frontend && npx playwright test`

### Feature 9: Seguridad
- **REQ-09:** Security by design verificable.
  - [ ] **AC-34:** Instrucciones maliciosas dentro de un documento no alteran el comportamiento del sistema ni ejecutan acciones.
    - *Verification Test:* `backend/tests/security/test_prompt_injection.py`
  - [ ] **AC-35:** Markdown/HTML peligroso se sanitiza antes de renderizar (XSS).
    - *Verification Test:* `frontend/src/utils/__tests__/sanitize.test.ts` + backend `test_xss_markdown.py`
  - [ ] **AC-36:** No existe fetch de URLs arbitrarias (SSRF); solo se permiten hosts locales configurados.
    - *Verification Test:* `backend/tests/security/test_ssrf.py`
  - [ ] **AC-37:** Rate limit responde `429` con `Retry-After`; cabeceras CSP/XFO/nosniff presentes.
    - *Verification Test:* `backend/tests/security/test_http_hardening.py`
  - [ ] **AC-38:** Logs redactan secretos y no vuelcan contenido documental completo.
    - *Verification Test:* `backend/tests/security/test_log_redaction.py`

### Feature 10: Backup y operaciones
- **REQ-10:** Backup consistente y restauración aislada verificada.
  - [ ] **AC-39:** `backup.sh`/API generan snapshot con SQLite backup API, manifiesto SHA-256 y verificación de integridad.
    - *Verification Test:* `backend/tests/integration/test_backup.py::test_backup_manifest`
  - [ ] **AC-40:** La restauración en directorio aislado reproduce documentos, chunks y grafo sin tocar la instalación activa.
    - *Verification Test:* `backend/tests/integration/test_backup.py::test_restore_isolated`
  - [ ] **AC-41:** `doctor.sh` detecta dependencias/modelos/espacio y devuelve códigos de salida correctos.
    - *Verification Test:* `bash scripts/doctor.sh --json`

### Feature 11: Rendimiento y regresión
- **REQ-11:** Umbrales medibles en hardware de referencia (8 CPU, 15 GB RAM, sin GPU).
  - [ ] **AC-42:** Ingesta de PDF de ~50 páginas < 120 s sin Ollama; búsqueda BM25 < 200 ms; fusión RRF < 300 ms.
    - *Verification Test:* `backend/tests/performance/test_perf_smoke.py`
  - [ ] **AC-43:** Suite completa de regresión pasa sin fallos ni skips injustificados.
    - *Verification Test:* `cd backend && uv run pytest -q`

---

## 4. UI/UX & AESTHETIC CONTRACT (`@ui-artisan` Gate)

- **Visual Direction:** "Instrumento de investigación": dark grafito, superficies escalonadas, acento verde tecnológico, densidad alta pero respirable, microinteracciones discretas.
- **Design Tokens (CSS Variables / Tailwind):**
  - Background Primary / Surface: `#0b0f0e` / `#121816`
  - Surface Raised / Border: `#18201d` / `#26332e`
  - Text Primary / Muted: `#e6f0ea` / `#8fa39a`
  - Accent Primary / Hover: `#3ddc97` / `#6ff0b3`
  - Semantic (Success / Warning / Danger): `#3ddc97` / `#e6b455` / `#ff6b6b`
  - Typography (Display / Body / Mono): `Space Grotesk`, `Inter`, `JetBrains Mono`
- **Mandatory UI States (100% de vistas con datos):**
  - [ ] **Loading State:** Skeletons estructurales contextuales.
  - [ ] **Empty State:** icono + mensaje + CTA primario.
  - [ ] **Error State:** tarjeta recuperable con `Retry`.
- **Responsiveness & Accessibility:**
  - [ ] Sin scroll horizontal en `375px`, `768px`, `1440px`.
  - [ ] Contraste WCAG AA y navegación por teclado con `focus-visible`.

---

## 5. EDGE CASES & ERROR HANDLING MATRIX

| Scenario | Trigger | Expected System Behavior | HTTP Status |
| :--- | :--- | :--- | :--- |
| Payload malformado | JSON inválido / tipos erróneos | Error uniforme con detalle por campo | `422` |
| Archivo no permitido | magic bytes no coinciden | Rechazo, sin copia inmutable | `415` |
| Archivo excesivo | tamaño/ratio > límite | Rechazo controlado, sin descompresión | `413` |
| ID inexistente | recurso no encontrado | 404 uniforme sin filtrar rutas | `404` |
| Ollama caído | timeout/conn refused | Degradación declarada, health `degraded` | `200` (consulta con aviso) |
| Job bloqueado | lease vencido | Recuperación automática, incremento de intentos | — |
| Cita manipulada | chunk/excerpt no coincide | Cita descartada + `invalid_citations` | `200` |
| Rate limit | > N req/min | Bloqueo temporal con `Retry-After` | `429` |
| Fallo BD | lock/timeout | Reintento acotado + error estructurado | `503` |
