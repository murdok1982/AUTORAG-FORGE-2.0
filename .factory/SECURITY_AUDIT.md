# SECURITY AUDIT — AUTORAG-FORGE 2.0

- **Auditor:** `@redteam-auditor`
- **Fecha:** 2026-11-27
- **Alcance:** backend completo, frontend, scripts, dependencias, almacenamiento, pipeline documental, RAG, backups.
- **Metodología:** OWASP ASVS/Top 10 + OWASP LLM Top 10 + revisión de código + pruebas adversariales automatizadas + `pip-audit` / `npm audit`.
- **Estado:** `COMPLETED`
- **Ready for Production Delivery:** **APPROVED** (0 CRITICAL, 0 HIGH)

---

## 1. Controles verificados

| ID | Control | Evidencia | Estado |
|---|---|---|---|
| SEC-01 | Magic bytes + validación estructural (no extensión) | `tests/security/test_file_security.py` | PASS |
| SEC-02 | Anti path traversal en nombres, assets y restores | `safe_join` + tests | PASS |
| SEC-03 | Anti ZIP bomb (ratio, total, entradas) | `test_zip_bomb_rejected` | PASS |
| SEC-04 | XML sin entidades externas (XXE) | `test_docx_xml_entity_rejected` | PASS |
| SEC-05 | Prompt injection: contexto como datos, sin herramientas | `test_prompt_injection.py` | PASS |
| SEC-06 | Citas revalidadas contra chunk/hash | `test_citation_tampering.py` | PASS |
| SEC-07 | SSRF: solo Ollama loopback, sin fetch de URLs | `test_ssrf.py` + Settings | PASS |
| SEC-08 | CORS explícito + CSP/XFO/nosniff | `test_http_hardening.py` | PASS |
| SEC-09 | Rate limit con 429/Retry-After | `test_rate_limit_enforced` | PASS |
| SEC-10 | Token admin + perímetro loopback | `test_admin_requires_token_when_configured` | PASS |
| SEC-11 | Redacción de secretos/rutas en logs | `test_log_redaction.py` | PASS |
| SEC-12 | Auditoría de acciones admin | `audit_log` + endpoints | PASS |
| SEC-13 | Backup íntegro y restore aislado | `test_backup.py` | PASS |
| SEC-14 | Dependencias sin HIGH/CRITICAL | `pip-audit`, `npm audit` | PASS |
| SEC-15 | XSS: Markdown saneado, sin HTML crudo | `Markdown.test.tsx` + CSP | PASS |
| SEC-16 | FTS injection saneada | `test_fts_injection_is_sanitized` | PASS |
| SEC-17 | Uploads concurrentes sin duplicar | `test_concurrent_same_upload_creates_one_document` | PASS |
| SEC-18 | Errores sin stack traces al cliente | `test_api_contract.py` | PASS |
| SEC-19 | Límite de tamaño en streaming de subida | `test_upload_too_large` | PASS |
| SEC-20 | Restore bloqueado fuera de `backups/restore` | `test_restore_rejects_traversal_target` | PASS |

## 2. Hallazgos y remediaciones

| ID | Severidad | Componente | Descripción | Remedio aplicado | Estado |
|---|---|---|---|---|---|
| SEC-AUD-001 | **HIGH** | `vitest`/`tinypool` (dev) | Prototype pollution/RCE en worker options (GHSA-5gmw-xhrv-c9v3, GHSA-85c8-ppgw-ccpr) | vitest 2.x → **5.1.2**; Vite 7 | **CORREGIDO** |
| SEC-AUD-002 | **HIGH** | `pillow` 11.3.0 | Múltiples CVE de procesamiento de imágenes (CVE-2026-112xxx, 96638, 128066…) | Pillow → **13.0.0** | **CORREGIDO** |
| SEC-AUD-003 | MEDIUM | `react-router` 6.x | Open redirect vía backslash (GHSA-wrjc-x8rr-h8h6) | react-router-dom → **7.18.7** | **CORREGIDO** |
| SEC-AUD-004 | MEDIUM | `pytest` 8.4.2 | PYSEC-2026-1845 | pytest → **9.2.0** | **CORREGIDO** |
| SEC-AUD-005 | LOW | `remark-math`/`katex` | ReDoS de bajo impacto en plugins Markdown | Riesgo aceptado: contenido local, saneado y sin entrada remota | ACEPTADO |
| SEC-AUD-006 | INFO | Parser PDF nativo | Un PDF malicioso podría explotar un fallo del parser | Ejecutar como usuario sin privilegios, mantener dependencias, no exponer la API | ACEPTADO |

**No se encontraron vulnerabilidades propias de severidad CRITICAL o HIGH** en el código de la aplicación tras las pruebas adversariales.

## 3. Pruebas ejecutadas (evidencia real)

```text
$ cd backend && uv run pytest tests/security -q
# incluye: file_security, prompt_injection, citation_tampering,
#          http_hardening, log_redaction, ssrf
34 passed

$ uv run pip-audit
No known vulnerabilities found

$ cd frontend && npm audit --audit-level=high
# 0 critical, 0 high; 4 low (remark-math/katex ReDoS)
```

| Fecha | Prueba | Resultado |
|---|---|---|
| 2026-11-27 | Path traversal, magic bytes, ZIP bomb, XXE, extensión manipulada | PASS |
| 2026-11-27 | Prompt injection con documento hostil; documento intacto, sin acciones | PASS |
| 2026-11-27 | Cita manipulada y marcador inventado | PASS (descartada) |
| 2026-11-27 | Host externo, CORS, CSP, XFO, rate limit, token admin | PASS |
| 2026-11-27 | Concurrencia de uploads del mismo archivo | PASS (1 documento) |
| 2026-11-27 | Backup íntegro, restore aislado, backup manipulado | PASS |
| 2026-11-27 | Dependencias Python/Node | PASS (0 high/critical) |
| 2026-11-27 | XSS en Markdown renderizado | PASS (sin script/onerror/href javascript) |

## 4. Controles por diseño (resumen)

- **Perímetro:** bind loopback, Host allowlist, CORS explícito, token admin opcional, rate limit por IP/grupo.
- **Archivos:** SHA-256, copia inmutable, límites, XML endurecido, nombres saneados, `safe_join`, assets por hash.
- **LLM:** prompt de sistema inmutable, contexto delimitado, sin herramientas, temperatura baja, salida validada, citas revalidadas.
- **Web:** CSP estricta, XFO DENY, nosniff, Referrer-Policy, Permissions-Policy, sin `dangerouslySetInnerHTML`, sanitización de Markdown, imágenes remotas bloqueadas.
- **Red:** único destino Ollama loopback, `follow_redirects=False`, sin endpoints de URL.
- **Datos:** `.env`/`storage` fuera de Git, logs redactados, auditoría, manifiestos de backup, restauración aislada.
- **Integridad:** FTS/vectores/outbox reconciliables; citas verificadas; `integrity_check` SQLite.

## 5. Limitaciones declaradas (no ocultas)

1. **Sin cifrado en reposo.** El perímetro es el usuario del SO y el disco. Se recomienda LUKS/ext4.
2. **exFAT no aplica permisos POSIX.** En este entorno de referencia el volumen es exFAT; `chmod` puede no tener efecto. Para datos sensibles usar ext4.
3. **Sin autenticación multiusuario.** No exponer en red sin proxy autenticado + TLS.
4. **Parser nativo.** PyMuPDF es código C; un archivo malicioso podría explotar una vulnerabilidad futura. Mantener actualizado y ejecutar sin privilegios.
5. **Modelo local manipulable.** Las defensas reducen el riesgo; el LLM no tiene herramientas ni efectos secundarios.
6. **Rate limit en memoria por proceso.** Suficiente para un proceso local; para múltiples instancias se necesitaría almacenamiento compartido.
7. **Backup de Qdrant lógico.** Los vectores se conservan como JSONL y se reconstruyen con reindexado; SQLite/grafo/documentos se restauran completos.

## 6. Veredicto

```text
CRITICAL: 0
HIGH:     0
MEDIUM:   0 abiertos (2 corregidos)
LOW:      4 aceptados (ReDoS de plugins Markdown)
INFO:     1 aceptado (parser nativo)

Ready for Production Delivery: APPROVED
```

La entrega cumple el gate de seguridad para un despliegue **local, monooperador y en loopback**. Las limitaciones anteriores deben comunicarse al operador y están documentadas en `docs/SECURITY.md`.

---

## 7. RE-AUDITORÍA P0/P1 — 2026-11-27 (segunda pasada)

**Alcance nuevo:** retrieval con scope, validación SSRF, rate limiter, almacenamiento de credenciales, aislamiento de parsers, citas.

### 7.1 Hallazgos propios y remediación

| ID | Severidad | Hallazgo | Evidencia del fallo | Remediación | Estado |
|---|---|---|---|---|---|
| SEC-P0-01 | **CRITICAL** | El fallback léxico de `RetrievalService.retrieve()` no filtraba por `scope_ids`; una consulta restringida podía devolver contenido de otro corpus si FTS5/Qdrant fallaban. | Revisión de código + `tests/security/test_scope_isolation.py` | Fallback con `doc_id IN (...)`, `_apply_scope()` en memoria, BM25 fallback filtrado, vecinos/grafo filtrados. | **CORREGIDO** |
| SEC-P0-02 | **HIGH** | SSRF por validación `startswith`: `http://127.0.0.1.evil.com` era aceptado como Ollama. | `app/config.py` previo | `app/core/net.py` con `urlsplit` + `ipaddress`, sin userinfo/query/fragment/backslash; doble validación en `OllamaClient`. | **CORREGIDO** |
| SEC-P0-03 | **HIGH** | `SlidingWindowLimiter` crecía sin cota con claves IP:grupo arbitrarias (DoS de memoria). | `app/security/rate_limit.py` previo | `max_keys`, barrido periódico, expulsión de la clave más antigua, métricas. | **CORREGIDO** |
| SEC-P0-04 | **HIGH** | Token administrativo en `localStorage` (robo vía XSS) sin CSRF ni sesión revocable. | `frontend/src/api/client.ts` previo | Cookie HttpOnly + SameSite=Strict, CSRF double-submit, rotación/revocación/expiración, validación de `Origin`. | **CORREGIDO** |
| SEC-P0-05 | **HIGH** | Parsers de documentos no confiables ejecutados en el proceso de la API sin límites. | `pipeline/runner.py` previo | Subproceso con rlimits, timeout, killpg, temp privado, salida acotada y limpieza; límite de páginas PDF. | **CORREGIDO** |
| SEC-P1-01 | MEDIUM | El rerank podía, en teoría, devolver IDs fuera del conjunto; no había barrera explícita. | `RetrievalService._rerank` | Solo reordena IDs presentes en `chunk_map`; barrera de scope posterior. | **CORREGIDO** |
| SEC-P1-02 | MEDIUM | Citación sin verificación criptográfica del fragmento. | `citations.py` | `chunk_hash` + SHA-256 del contenido persistido; cita inválida si difiere. | **CORREGIDO** |
| SEC-P1-03 | MEDIUM | Ingesta y borrado no exigían admin cuando había token configurado. | Rutas de ingesta/chat/evaluación | `require_admin` en upload/scan/reprocess/cancel/jobs/delete conversación/synthetic. | **CORREGIDO** |
| SEC-P1-04 | LOW | Symlink en inbox podía apuntar fuera de `storage/`. | `validate_upload` | Rechazo explícito de symlinks + prueba. | **CORREGIDO** |

### 7.2 Evidencia ejecutada

```text
$ cd backend && uv run pytest tests/security tests/unit/test_net.py tests/unit/test_rate_limit.py tests/unit/test_sessions_repo.py tests/unit/test_security_utils.py -q
# 102 pruebas de seguridad/endurecimiento PASS (incluye las nuevas)

$ bash scripts/frontend.sh e2e
1 passed

$ uv run pip-audit
No known vulnerabilities found
```

`npm audit` reporta **4 vulnerabilidades LOW** en KaTeX (prototype pollution con `trust`), sin ruta de explotación en este producto porque el Markdown pasa por `rehype-sanitize` y no se permite HTML/trust del usuario. Se planifica actualización breaking (T-075).

### 7.3 Veredicto de la segunda pasada

```text
CRITICAL: 0 (1 corregido)
HIGH:     0 (4 corregidos)
MEDIUM:   0 abiertos (3 corregidos)
LOW:      4 advisories npm aceptados + riesgos residuales R-20..R-27

Ready for Production Delivery: APPROVED (local, monooperador, loopback)
```

**Condición:** el veredicto aplica al despliegue local documentado. No autoriza exponer la API en redes no confiables ni afirmar escalado a millones de chunks.

---

## 8. RE-AUDITORÍA V4 — 2026-12-04

**Alcance nuevo:** verificación canónica de citas, claims con contradicción,
reindexación transaccional, outbox con leases, validación de embeddings y
guardia de sandbox.

### 8.1 Hallazgos y remediación

| ID | Severidad | Hallazgo | Evidencia | Remediación | Estado |
|---|---|---|---|---|---|
| SEC-V4-01 | **CRITICAL** | `cross-spawn` 7.0.0–7.0.6 (dev, transitivo) con inyección de comandos en Windows | `npm audit` 2026-12-04 | `npm audit fix` en el árbol ext4; lockfile actualizado | **CORREGIDO** |
| SEC-V4-02 | MEDIUM | Hash de cita ausente se omitía en vez de rechazarse | `citations.py` previo | `verify_citation(... require_hash=True)` en producción | **CORREGIDO** |
| SEC-V4-03 | MEDIUM | Cita histórica sin procedencia ni motivo de rechazo | `citations` previo | migración 009 + `verification_json` | **CORREGIDO** |
| SEC-V4-04 | MEDIUM | Reindexación podía dejar el documento sin chunks | `runner.py` previo | swap transaccional + historial | **CORREGIDO** |
| SEC-V4-05 | MEDIUM | Outbox reintentaba indefinidamente un fallo persistente | `indexing.py` previo | leases, backoff, `max_attempts`, DLQ | **CORREGIDO** |
| SEC-V4-06 | MEDIUM | Lote de embeddings inválido podía borrar el índice anterior | `indexing.py` previo | validación antes de borrar/escribir | **CORREGIDO** |
| SEC-V4-07 | MEDIUM | Sandbox desactivable sin confirmación | `config.py` previo | `AUTORAG_ALLOW_UNSAFE_PARSER` | **CORREGIDO** |
| SEC-V4-08 | LOW | KaTeX 0.16 advisory de prototype pollution | `npm audit` | `rehype-sanitize`; actualización breaking pendiente | ACEPTADO |

### 8.2 Evidencia ejecutada

```text
$ uv run pip-audit
No known vulnerabilities found

$ npm audit --audit-level=high
4 low severity vulnerabilities (KaTeX)
0 critical, 0 high

$ uv run pytest -q --cov=app
459 passed, 87 % cobertura
# incluye tests/security completo (traversal, zip/XML, SSRF, citas,
# prompt injection, scope, sesiones, rate limit, logs, sandbox)
```

### 8.3 Veredicto V4

```text
CRITICAL: 0 (1 corregido: cross-spawn)
HIGH:     0
MEDIUM:   0 abiertos (6 corregidos)
LOW:      4 aceptados (KaTeX; sin ruta de explotación con rehype-sanitize)

Ready for Production Delivery: CONDITIONAL
```

**Condición:** la entrega sigue limitada a local, monooperador y loopback. No
se autoriza exponerla en red ni declarar escalado a 1M de chunks sin benchmark.
