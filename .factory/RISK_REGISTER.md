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

---

## RIESGOS RESIDUALES TRAS HARDENING (2026-11-27)

| ID | Riesgo | Severidad | Estado | Mitigación |
|---|---|---|---|---|
| R-20 | BM25 FTS5 escala lineal: ~209 ms p95 a 100k chunks | MEDIUM | Aceptado/documentado | Benchmark reproducible; sharding/motor externo en T-072 |
| R-21 | Sandbox sin namespace de red | LOW | Aceptado | Worker sin URL/credenciales; sin APIs de red en parsers |
| R-22 | Cookie no `Secure` sobre HTTP loopback | LOW | Aceptado | SameSite=Strict + CSRF + loopback; `Secure` automático con https |
| R-23 | Rate limiter en memoria por proceso | LOW | Aceptado | Mono-worker soportado; métricas visibles |
| R-24 | KaTeX 0.11–0.18 advisory LOW (prototype pollution) | LOW | Pendiente T-075 | Render con `rehype-sanitize`; actualización breaking planificada |
| R-25 | OCR bajo 2048 MB de RLIMIT_AS se bloquea | LOW | Documentado | Default 3072 MB configurable |
| R-26 | Sin juez semántico LLM en evaluación | MEDIUM | Declarado | Métricas léxicas explícitas; no se presentan como veredicto |
| R-27 | Cobertura global 84% (<85% objetivo) | LOW | Declarado | Módulos críticos 82–98%; tests nuevos en suites |

---

## REGISTRO V3 (2026-12-02)

> IDs nuevos con prefijo `R3-` para evitar la duplicidad `R-20` del registro
> histórico anterior. El registro previo se conserva como evidencia.

| ID | Riesgo | Prob. | Impacto | Mitigación / evidencia | Estado |
|---|---|---|---|---|---|
| R3-01 | Cita inexistente sobrevive al filtrado | Media | Alto | Corregido en `ce9c544`: neutralización total y sin sustitución arbitraria; paridad SSE probada | **Mitigado** |
| R3-02 | Divergencia normal vs SSE en validación | Media | Alto | `RagService._finalize` único; `test_citation_parity.py` | **Mitigado** |
| R3-03 | Afirmación sin respaldo presentada como hecho | Media | Alto | `claims.py`: `INSUFFICIENT_EVIDENCE`/`UNKNOWN`; nunca FACT sin evidencia | **Mitigado (léxico)** |
| R3-04 | Nivel 3 léxico confundido con NLI/certeza | Media | Medio | `method=lexical_overlap` + nota explícita en `claim_summary` y limitaciones | **Declarado** |
| R3-05 | Referencias de verificación SDD falsas | Alta | Alto | Detectadas 28/43; V3-004 en curso | **Abierto** |
| R3-06 | Cobertura 83 % < 90 % | Alta | Medio | Tests nuevos por módulo crítico; V3-017 | **Abierto** |
| R3-07 | Sin Query Planner: recuperación fija | Media | Medio | V3-005 | **Abierto** |
| R3-08 | Sin memoria de conocimiento auditable | Media | Medio | V3-011 | **Abierto** |
| R3-09 | Sin cifrado en reposo | Baja | Alto | V3-015 | **Abierto** |
| R3-10 | Sin SBOM/reproducibilidad de build | Media | Medio | V3-015 | **Abierto** |
| R3-11 | Formatos documentales no cubiertos | Media | Medio | V3-009 | **Abierto** |
| R3-12 | Escala >250k chunks no medida | Media | Medio | V3-012 | **Abierto** |
| R3-13 | Multimodal no verificable sin VLM local | Alta | Bajo | Degradación honesta; no se declara verificado | **Declarado** |
| R3-14 | Frontend sin Evidence Explorer/Agent Monitor | Media | Bajo | V3-014 | **Abierto** |
| R3-15 | KaTeX advisory LOW | Baja | Bajo | `rehype-sanitize`; actualización breaking T-075 | **Aceptado** |

### Regla de gate
Ningún `R3-*` con impacto Alto puede permanecer **Abierto** en una release
declarada lista. Los riesgos **Declarados** deben aparecer en `/system/health`
o en las limitaciones de la respuesta cuando afecten al resultado.
