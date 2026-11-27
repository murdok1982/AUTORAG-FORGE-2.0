# RISK REGISTER — AUTORAG-FORGE 2.0

| ID | Riesgo | Prob. | Impacto | Mitigación | Estado |
|---|---|---|---|---|---|
| R-01 | Ollama no instalado en el entorno → sin LLM/embeddings semánticos | Alta | Alto | Cliente real + detección; fallback determinista y respuesta extractiva citada; health lo declara; reindexado versionado al activar Ollama | **Mitigado y probado** |
| R-02 | Sin GPU ni VRAM detectable | Alta | Medio | Perfiles CPU, lotes pequeños, `vram_detectable=false` visible; límites documentados | Mitigado |
| R-03 | Python 3.14 incompatible con ruedas nativas | Alta | Alto | `.venv` con Python 3.12 vía `uv`, versión fijada | Mitigado |
| R-04 | Docling pesado/lento sin GPU | Media | Medio | PyMuPDF primario, Docling opcional documentado (ADR-003) | Mitigado |
| R-05 | OCR degradado sin Tesseract/RapidOCR | Media | Alto | RapidOCR empaquetado y probado sobre PDF escaneado; estado honesto si falla | **Mitigado** |
| R-06 | ZIP bomb / XML malicioso | Media | Alto | Límites de tamaño, ratio, entradas y parser XML endurecido + tests | Mitigado |
| R-07 | Prompt injection desde documentos | Media | Alto | Contexto delimitado como datos, sin herramientas, guardas y test de regresión | Mitigado |
| R-08 | Corrupción/inconsistencia SQLite↔Qdrant | Media | Alto | Outbox, upserts deterministas, reconciliación y checks de integridad | Mitigado |
| R-09 | Pérdida de datos por backup inconsistente | Baja | Crítico | SQLite Backup API, mutex de escritura, manifiesto SHA-256, restore aislado probado | Mitigado |
| R-10 | Alucinaciones/citas falsas | Media | Alto | Citas revalidadas contra chunk y hash; umbral de cobertura; salida "sin evidencia" | Mitigado |
| R-11 | Exposición de la API en red | Baja | Crítico | Bind loopback, CORS explícito, token admin, advertencia en health | Mitigado |
| R-12 | Dependencias vulnerables | Media | Medio | Upgrades de seguridad (Pillow 13, pytest 9.2, vitest 5.1.2, react-router 7.18.7); `pip-audit` 0 y `npm audit` 0 high/critical | **Mitigado** |
| R-13 | Qdrant local con escritores concurrentes | Baja | Alto | Un proceso, 1 worker, semáforos; documentado | Mitigado |
| R-14 | Rendimiento en bibliotecas grandes | Media | Medio | Índices, batching, límites de contexto; camino a Qdrant server documentado | Aceptado |
| R-15 | Instalación sin red en el futuro | Baja | Medio | Dependencias instaladas una vez; operación offline; `doctor.sh` valida | Mitigado |
| R-16 | Frontend sin Node en el sistema | Alta | Medio | Node LTS local en `$AUTORAG_NODE_HOME` (ext4) vía script | **Mitigado** |
| R-17 | Tests E2E Playwright pesados | Media | Bajo | Flujo E2E acotado, chromium headless, 4.3 s | **Mitigado** |
| R-18 | Deriva de alcance (12 fases) | Alta | Medio | TASKS.md atómico + gates de verificación | Controlado |

| R-19 | exFAT sin symlinks ni permisos POSIX | Alta | Medio | venv/Node/node_modules en ext4; `frontend/dist` copiado; limitación declarada en docs y doctor | **Mitigado y documentado** |
| R-20 | Vulnerabilidades en dependencias de desarrollo | Media | Medio | Auditoría y upgrades breaking controlados; 0 high/critical | **Mitigado** |
