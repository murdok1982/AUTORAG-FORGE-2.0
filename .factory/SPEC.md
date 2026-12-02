# PROJECT SPECIFICATION (SINGLE SOURCE OF TRUTH)

- **Project Name:** AutoRAG-Forge 2.0 — Local Knowledge Intelligence Platform
- **Status:** `CONDITIONAL` — P0/P1 verificados; P2 declarados (ver TASKS.md)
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
| `admin` | Operador autenticado | `X-API-Token` o sesión (cookie HttpOnly + CSRF) | Settings, mantenimiento, backup, borrado, reindexación, ingesta |
| `remote` | Cualquier origen no-loopback | Bloqueado por middleware | Ninguno |

- Si `AUTORAG_API_TOKEN` está vacío, los endpoints admin solo aceptan peticiones desde `127.0.0.1`/`::1` (modo local) o una sesión local.
- Toda mutación con `Origin` externo se rechaza con 403; las sesiones expiran, rotan y se revocan.
- Nunca se exponen endpoints de filesystem arbitrario.

---

## 3. FUNCTIONAL REQUIREMENTS & ACCEPTANCE CRITERIA

> **Regla para `@qa-verifier`:** Ningún `AC-XX` puede marcarse `[x]` sin un test automatizado o comando de verificación ejecutado con éxito.

### Feature 1: Ingesta documental (`ENGINE 01`)
- **REQ-01:** Importar PDF/EPUB/DOCX/TXT/MD con validación de magic bytes, SHA-256, deduplicación, copia inmutable y pipeline de 9 etapas.
  - [x] **AC-01:** **Dado** un PDF digital, **cuando** se envía a `POST /api/v1/ingestion/upload`, **entonces** el documento termina `READY` con chunks y páginas > 0.
    - *Verification Test:* `backend/tests/unit/test_parsers.py::test_pdf_digital`
  - [x] **AC-02:** **Dado** un PDF escaneado sin capa de texto, **cuando** se ingiere con OCR habilitado, **entonces** se extrae texto OCR con confianza registrada.
    - *Verification Test:* `backend/tests/e2e/test_formats.py::test_scanned_pdf_ocr`
  - [x] **AC-03:** EPUB, DOCX, TXT y Markdown se ingieren preservando metadatos y estructura (título/encabezados).
    - *Verification Test:* `backend/tests/e2e/test_formats.py::test_formats_pipeline`
  - [x] **AC-41:** HTML local, CSV, JSON, XML, XLSX y PPTX se ingieren con detección por contenido, límites de estructura y degradación declarada (sin macros ni fórmulas).
    - *Verification Test:* `backend/tests/unit/test_structured_parsers.py` y `backend/tests/integration/test_structured_ingestion.py`
  - [x] **AC-04:** Reimportar el mismo archivo no crea duplicados: responde `duplicate=true` y referencia el doc existente.
    - *Verification Test:* `backend/tests/integration/test_ingestion.py::test_duplicate_detection`
  - [x] **AC-05:** Un nombre con `../` o ruta absoluta se rechaza sin escribir fuera de `storage/`.
    - *Verification Test:* `backend/tests/security/test_file_security.py::test_path_traversal_filename_sanitized`
  - [x] **AC-06:** Archivo > `MAX_FILE_SIZE_MB` o ratio de compresión anómalo se rechaza con `413`/`422` controlado.
    - *Verification Test:* `backend/tests/security/test_file_security.py::test_zip_bomb_rejected`

### Feature 2: Persistencia e indexación (`ENGINE 02`)
- **REQ-02:** SQLite WAL + FTS5 y Qdrant local consistentes mediante patrón Outbox y reconciliación.
  - [x] **AC-07:** Todo chunk insertado en Qdrant existe en SQLite y FTS5; la reconciliación detecta y corrige desajustes.
    - *Verification Test:* `backend/tests/integration/test_indexing.py::test_outbox_flush_and_reconcile`
  - [x] **AC-08:** Cambiar el modelo/dimensión de embeddings crea una colección versionada nueva y permite rollback sin pérdida.
    - *Verification Test:* `backend/tests/integration/test_indexing.py::test_index_version_activation_and_rollback`
  - [x] **AC-09:** Reindexar un documento reemplaza sus vectores sin duplicar puntos.
    - *Verification Test:* `backend/tests/integration/test_indexing.py::test_reindex_is_idempotent`

### Feature 3: Cola y resiliencia (`ENGINE 06`)
- **REQ-03:** Cola SQLite persistente con leases, heartbeats, checkpoints, reintentos y DLQ.
  - [x] **AC-10:** Un job interrumpido a mitad de pipeline se reanuda desde el último checkpoint tras reiniciar el worker.
    - *Verification Test:* `backend/tests/integration/test_queue.py::test_resume_after_crash_skips_completed_stages`
  - [x] **AC-11:** Leases vencidos se recuperan; tras `JOB_RETRY_LIMIT` el job pasa a DLQ con error registrado.
    - *Verification Test:* `backend/tests/integration/test_queue.py::test_lease_recovery_and_dlq`
  - [x] **AC-12:** Cancelación cooperativa detiene el pipeline en el siguiente checkpoint y marca `CANCELLED`.
    - *Verification Test:* `backend/tests/integration/test_queue.py::test_cooperative_cancellation`

### Feature 4: IA local (`ENGINE 05 base` + recursos)
- **REQ-04:** Cliente Ollama asíncrono con descubrimiento, timeouts, reintentos/backoff, cancelación y métricas; degradación real declarada.
  - [x] **AC-13:** Sin Ollama, `/api/v1/system/health` reporta `ollama: unavailable` y el sistema sigue operativo con embeddings fallback y respuesta extractiva etiquetada.
    - *Verification Test:* `backend/tests/integration/test_ollama_degradation.py::test_offline_degradation_answers_extractively`
  - [x] **AC-14:** Seleccionar un modelo inexistente devuelve `422` con lista de modelos válidos; nunca cambia de modelo en silencio.
    - *Verification Test:* `backend/tests/integration/test_settings.py::test_patch_model_rejected_without_ollama`

### Feature 5: Grafo y análisis cruzado (`ENGINE 03`)
- **REQ-05:** Extracción de entidades, relaciones y claims con evidencia; resolución auditables; comunidades; cross-linking; contradicciones.
  - [x] **AC-15:** Cada entidad/relación/claim conserva `doc_id`, `chunk_id`, página, excerpt y confianza.
    - *Verification Test:* `backend/tests/integration/test_graph.py::test_graph_provenance_is_preserved`
  - [x] **AC-16:** El grafo expone nodos/aristas persistentes filtrables y comunidades calculadas.
    - *Verification Test:* `backend/tests/integration/test_graph.py::test_graph_api_nodes_edges_and_filters`
  - [x] **AC-17:** El análisis cruzado clasifica coincidencia/refuerzo/ampliación/matización/contradicción/insuficiente y adjunta evidencia de ambos documentos.
    - *Verification Test:* `backend/tests/integration/test_insights.py::test_cross_analysis_detects_contradiction`
  - [x] **AC-18:** La fusión de entidades exige similitud + contexto y queda registrada en `entity_merges` con posibilidad de deshacer.
    - *Verification Test:* `backend/tests/unit/test_entity_resolution.py`

### Feature 6: RAG y reasoning (`ENGINE 04`)
- **REQ-06:** Modos HYBRID, GRAPH_SYNTHESIS, CONTRADICTIONS y SCOPED con citas verificables y streaming.
  - [x] **AC-19:** BM25 devuelve el chunk relevante para una consulta léxica conocida.
    - *Verification Test:* `backend/tests/integration/test_rag.py::test_bm25_returns_relevant_chunk`
  - [x] **AC-20:** La búsqueda vectorial devuelve vecinos semánticos del chunk esperado.
    - *Verification Test:* `backend/tests/integration/test_rag.py::test_vector_search_returns_neighbours`
  - [x] **AC-21:** RRF fusiona ambas listas con `k=60` y orden determinista.
    - *Verification Test:* `backend/tests/unit/test_rrf.py`
  - [x] **AC-22:** Toda respuesta incluye citas con `doc_id`, `chunk_id`, páginas y excerpt existente en BD.
    - *Verification Test:* `backend/tests/integration/test_rag.py::test_hybrid_query_with_valid_citations`
  - [x] **AC-23:** Citas inventadas, manipuladas o inexistentes se detectan y neutralizan; se reporta `invalid_citations` y normal/SSE aplican la misma regla.
    - *Verification Test:* `backend/tests/security/test_citation_tampering.py` y `backend/tests/integration/test_citation_parity.py`
  - [x] **AC-24:** El endpoint SSE emite eventos `retrieval`, `tokens`, `citations`, `done`/`error` con contrato estable.
    - *Verification Test:* `backend/tests/integration/test_chat_stream.py`
  - [x] **AC-25:** GraphRAG recupera evidencia conectada por entidades y limita la expansión a 2 saltos.
    - *Verification Test:* `backend/tests/integration/test_rag.py::test_graph_synthesis_expands_entities`
  - [x] **AC-26:** Sin evidencia suficiente responde explícitamente que no hay información, sin inventar.
    - *Verification Test:* `backend/tests/unit/test_answer_guard.py`
  - [x] **AC-27:** Las conversaciones y mensajes persisten y pueden recuperarse por ID.
    - *Verification Test:* `backend/tests/integration/test_conversations.py`
  - [x] **AC-39:** Toda respuesta expone afirmaciones atómicas tipadas con estado de verificación; sin evidencia quedan en `INSUFFICIENT_EVIDENCE` y nunca se promocionan a `FACT`; el nivel 3 se declara `lexical_overlap`.
    - *Verification Test:* `backend/tests/unit/test_claims.py`
  - [x] **AC-40:** Cada consulta genera un plan de recuperación justificado (intención, complejidad, etapas activas) visible en query y SSE; el planner no altera pesos de fusión sin evidencia medida.
    - *Verification Test:* `backend/tests/unit/test_planner.py` y `backend/tests/integration/test_planner_api.py`
  - [x] **AC-42:** Existe un registro unificado de modelos, embeddings, parsers, chunking, índices y datasets con checksum inmutable, activación y rollback auditables; activar embeddings de dimensión distinta exige reindexación explícita.
    - *Verification Test:* `backend/tests/integration/test_registry.py`
  - [x] **AC-43:** La memoria de conocimiento exige procedencia con `source`, soporta caducidad, se audita y nunca se inyecta como evidencia ni se presenta como verdad documental.
    - *Verification Test:* `backend/tests/integration/test_memory.py`

### Feature 7: Evaluación (`ENGINE 05`)
- **REQ-07:** Laboratorio con datasets, métricas de recuperación/generación y benchmarks repetibles.
  - [x] **AC-28:** Recall@K, Precision@K, MRR y nDCG se calculan con valores verificables por fórmula.
    - *Verification Test:* `backend/tests/unit/test_metrics.py`
  - [x] **AC-29:** Un benchmark completo sobre dataset sintético se ejecuta, persiste y puede compararse entre ejecuciones.
    - *Verification Test:* `backend/tests/integration/test_evaluation.py`

### Feature 8: API y frontend
- **REQ-08:** API REST `/api/v1` documentada y frontend conectado a datos reales con estados completos.
  - [x] **AC-44:** El chat muestra el panel de evidencia con tipo y estado de cada afirmación y el plan de recuperación (intención, complejidad, etapas) usando datos reales de la API.
    - *Verification Test:* `frontend/src/lib/__tests__/claims.test.ts` y `bash scripts/frontend.sh typecheck && lint && test`
  - [x] **AC-30:** OpenAPI válido, errores uniformes, paginación y 404 consistente para IDs inexistentes.
    - *Verification Test:* `backend/tests/integration/test_api_contract.py`
  - [x] **AC-31:** Dashboard consume métricas reales (documentos, entidades, jobs, recursos).
    - *Verification Test:* `frontend/src/features/dashboard/__tests__/dashboard.test.tsx`
  - [x] **AC-32:** `tsc --noEmit`, ESLint y build de producción pasan sin errores; todas las rutas renderizan con API mockeada y estados loading/empty/error.
    - *Verification Test:* `cd frontend && npm run typecheck && npm run lint && npm run build && npx vitest run`
  - [x] **AC-33:** E2E Playwright: ingesta vía UI, biblioteca muestra documento, chat muestra citas y grafo renderiza nodos.
    - *Verification Test:* `cd frontend && npx playwright test`

### Feature 9: Seguridad
- **REQ-09:** Security by design verificable.
  - [x] **AC-34:** Instrucciones maliciosas dentro de un documento no alteran el comportamiento del sistema ni ejecutan acciones.
    - *Verification Test:* `backend/tests/security/test_prompt_injection.py`
  - [x] **AC-35:** Markdown/HTML peligroso se sanitiza antes de renderizar (XSS).
    - *Verification Test:* `frontend/src/lib/__tests__/sanitize.test.ts`, `frontend/src/components/__tests__/Markdown.test.tsx` y `backend/tests/security/test_prompt_injection.py::test_document_content_is_data_not_html`
  - [x] **AC-36:** No existe fetch de URLs arbitrarias (SSRF); solo se permiten hosts locales configurados.
    - *Verification Test:* `backend/tests/security/test_ssrf.py`
  - [x] **AC-37:** Rate limit responde `429` con `Retry-After`; cabeceras CSP/XFO/nosniff presentes.
    - *Verification Test:* `backend/tests/security/test_http_hardening.py`
  - [x] **AC-38:** Logs redactan secretos y no vuelcan contenido documental completo.
    - *Verification Test:* `backend/tests/security/test_log_redaction.py`

### Feature 10: Backup y operaciones
- **REQ-10:** Backup consistente y restauración aislada verificada.
  - [x] **AC-39:** `backup.sh`/API generan snapshot con SQLite backup API, manifiesto SHA-256 y verificación de integridad.
    - *Verification Test:* `backend/tests/integration/test_backup.py::test_backup_manifest_and_verification`
  - [x] **AC-40:** La restauración en directorio aislado reproduce documentos, chunks y grafo sin tocar la instalación activa.
    - *Verification Test:* `backend/tests/integration/test_backup.py::test_restore_isolated_reproduces_data`
  - [x] **AC-41:** `doctor.sh` detecta dependencias/modelos/espacio y devuelve códigos de salida correctos.
    - *Verification Test:* `bash scripts/doctor.sh --json`

### Feature 11: Rendimiento y regresión
- **REQ-11:** Umbrales medibles en hardware de referencia (8 CPU, 15 GB RAM, sin GPU).
  - [x] **AC-42:** Ingesta de PDF de ~50 páginas < 120 s sin Ollama; búsqueda BM25 < 200 ms; fusión RRF < 300 ms.
    - *Verification Test:* `backend/tests/performance/test_perf_smoke.py`
  - [x] **AC-43:** Suite completa de regresión pasa sin fallos ni skips injustificados.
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

---

## 4. HARDENING P0/P1 — CRITERIOS ADICIONALES (2026-11-27)

> Todos los AC de esta sección tienen prueba automatizada en la suite ejecutada.

### Scope y SSRF
- [x] **AC-44:** Una consulta con `scope.doc_ids=[A]` no devuelve chunks de B aunque BM25 lance una excepción y el vector store devuelva un hit de B.
  - *Test:* `backend/tests/security/test_scope_isolation.py::test_foreign_vector_hits_are_discarded`
- [x] **AC-45:** El fallback LIKE de `ChunkRepository.bm25` aplica el filtro de documentos.
  - *Test:* `...::test_bm25_internal_like_fallback_respects_scope`
- [x] **AC-46:** La expansión de vecinos descarta filas de otro documento.
  - *Test:* `...::test_neighbor_expansion_cannot_escape_scope`
- [x] **AC-47:** `OLLAMA_BASE_URL` rechaza `127.0.0.1.evil.com`, `localhost.evil.com`, userinfo, query, fragmento, barras invertidas y puertos inválidos.
  - *Test:* `backend/tests/unit/test_net.py`
- [x] **AC-48:** Exponer la API fuera de loopback exige `AUTORAG_ALLOW_PUBLIC_BIND=true`.
  - *Test:* `...::test_settings_reject_public_bind_without_ack`

### Rate limiting y sesiones
- [x] **AC-49:** Con 500 claves y `max_keys=10`, el número de buckets nunca supera 10 y hay métricas de expulsión.
  - *Test:* `backend/tests/unit/test_rate_limit.py::test_buckets_are_bounded_and_oldest_is_evicted`
- [x] **AC-50:** El login emite cookie HttpOnly + SameSite=Strict y nunca devuelve el token de sesión.
  - *Test:* `backend/tests/security/test_sessions.py::test_login_sets_httponly_strict_cookie`
- [x] **AC-51:** Una mutación autenticada por cookie sin `X-CSRF-Token` responde 403.
  - *Test:* `...::test_mutation_requires_csrf_when_using_cookie`
- [x] **AC-52:** Rotar la sesión invalida el CSRF anterior.
  - *Test:* `...::test_rotation_invalidates_previous_csrf`
- [x] **AC-53:** Una sesión expirada o revocada responde 401 en endpoints admin.
  - *Test:* `...::test_expired_session_is_rejected` y `test_logout_revokes_session`
- [x] **AC-54:** Una mutación con `Origin` externo se bloquea con 403.
  - *Test:* `...::test_cross_site_mutation_blocked_even_with_loopback`
- [x] **AC-55:** El frontend no guarda credenciales en `localStorage`.
  - *Test:* `frontend/src/api/__tests__/client.test.ts::never stores credentials in localStorage`

### Sandbox documental
- [x] **AC-56:** El parsing se ejecuta en subproceso aislado y el timeout mata el grupo sin dejar temporales.
  - *Test:* `backend/tests/security/test_parser_sandbox.py`
- [x] **AC-57:** Un documento symlink es rechazado antes de copiarse.
  - *Test:* `backend/tests/security/test_file_security.py::test_symlink_document_is_rejected`
- [x] **AC-58:** ZIP con traversal, cifrado, XXE, exceso de entradas, XML >4 MB o ratio anómalo se rechaza.
  - *Test:* `backend/tests/unit/test_security_utils.py`

### RAG/Evaluación/Observabilidad
- [x] **AC-59:** Weighted RRF es determinista y el peso 0 desactiva una fuente.
  - *Test:* `backend/tests/unit/test_retrieval_fusion.py`
- [x] **AC-60:** Una cita con hash de fragmento alterado es inválida.
  - *Test:* `backend/tests/unit/test_citations.py::test_chunk_hash_integrity_is_verified`
- [x] **AC-61:** Métricas de contexto, grounding y citas se calculan por fórmula verificada.
  - *Test:* `backend/tests/unit/test_metrics.py`
- [x] **AC-62:** El dashboard registra histórico acotado sin secretos y `/system/history` lo devuelve.
  - *Test:* `backend/tests/integration/test_insights.py::test_observability_history_records_aggregates`
- [x] **AC-63:** Build, typecheck, lint, Vitest y Playwright del frontend pasan con el flujo de sesión.
  - *Evidencia:* comandos en `.factory/ITERATION_LOG.md` y `.factory/FINAL_REPORT.md`

### Pendientes explícitos (no marcados)
- [ ] Query rewriting con LLM local.
- [ ] Benchmark 1M chunks/multi-worker.
- [ ] Namespace de red para parsers.
- [ ] Actualización breaking de KaTeX 0.19.

### Evidencia 3.0 (verificada)
- [x] **AC-64:** El chunking elige perfil por formato, densidad y presupuesto de contexto, y la versión queda en cada chunk.
  - *Test:* `backend/tests/unit/test_chunking_policy.py`
- [x] **AC-65:** La evaluación calcula y persiste métricas de respaldo por afirmación por resultado.
  - *Test:* `backend/tests/unit/test_metrics.py` y `backend/tests/integration/test_evaluation.py`
- [x] **AC-66:** Existe un SDK Python tipado que solo acepta endpoints loopback y mapea errores uniformes.
  - *Test:* `backend/tests/unit/test_sdk.py`
- [x] **AC-67:** Se genera un SBOM CycloneDX 1.5 local desde los lockfiles, sin red.
  - *Test:* `backend/tests/unit/test_sbom.py`
- [x] **AC-68:** Toda respuesta incluye traza de agentes con aprobación del supervisor; un fallo de scope bloquea la entrega.
  - *Test:* `backend/tests/unit/test_agents.py` y `backend/tests/integration/test_citation_parity.py`
- [x] **AC-69:** Relaciones y afirmaciones admiten intervalos de validez; el grafo y `/relations` filtran por `as_of` y existe historial de entidad.
  - *Test:* `backend/tests/integration/test_graph.py::test_temporal_relation_filtering_and_history`
