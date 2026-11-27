# SPEC-001 — Security Hardening (P0)

## Problema
La auditoría inicial detectó cuatro riesgos P0: (1) el fallback léxico de recuperación no respetaba `scope_ids`; (2) la validación de `OLLAMA_BASE_URL` usaba `startswith`, vulnerable a `127.0.0.1.evil.com`; (3) el rate limiter crecía sin cota; (4) el token administrativo se guardaba en `localStorage` (expuesto a XSS) y no había CSRF.

## Objetivo
Cerrar los cuatro vectores sin degradar la operación local ni introducir dependencias externas.

## Estado actual
`IMPLEMENTED` + `TESTED` + `VERIFIED`.

## Comportamiento esperado
- Toda recuperación con scope activo devuelve exclusivamente chunks de documentos autorizados, incluso si BM25, Qdrant o el fallback fallan.
- Solo se aceptan URLs http(s) con host loopback real, sin credenciales, query, fragmento ni barras invertidas.
- El limitador tiene cota de claves, barrido y métricas; nunca crece sin límite.
- El token se canjea por una cookie HttpOnly + SameSite=Strict; las mutaciones exigen `X-CSRF-Token`; las sesiones expiran, rotan y se revocan.

## Requisitos funcionales
1. `retrieve()` aplica scope en SQL, Qdrant, fallback y fusión (doble barrera en memoria).
2. `ChunkRepository.bm25()` aplica scope también en su fallback LIKE.
3. `app/core/net.py` valida host con `ipaddress`; `Settings` y `OllamaClient` lo usan.
4. `SlidingWindowLimiter` con `max_keys`, expulsión, barrido cada 256 llamadas y métricas.
5. Tabla `admin_sessions` (solo hashes), endpoints `/session/*`, CSRF de doble envío, validación de `Origin` en mutaciones.
6. Exponer postura en `/system/security`.

## Requisitos no funcionales
- Sin telemetría, sin red externa, sin nuevas dependencias.
- Rate limiter determinista y thread-safe.
- Cookie `Secure` cuando el esquema sea https.
- Sin tokens en logs ni respuestas.

## Contratos
- `POST /api/v1/session/login {token}` → `{csrf_token, expires_at, session_id}` + cookies.
- `POST /api/v1/session/logout|rotate|revoke-all`, `GET /session`, `GET /session/list`.
- `GET /api/v1/system/security` → métricas de rate limit, sesiones, bind y sandbox.
- Errores: `FORBIDDEN` (403) para CSRF/Origin, `UNAUTHORIZED` (401) para credenciales.

## Modelo de datos
`admin_sessions(id, token_hash UNIQUE, csrf_hash, created_at, last_seen_at, expires_at, revoked_at, ip, user_agent)`.

## Riesgos
- Cookie sobre HTTP local no puede ser `Secure`; se documenta y se activa automáticamente con https.
- El modo sin token sigue permitiendo loopback; se compensa con validación de `Origin` y CSRF si hay sesión.
- Rate limiter en memoria por proceso (un solo worker soportado).

## Pruebas
- `tests/security/test_scope_isolation.py` (5 casos adversariales con dos corpus).
- `tests/unit/test_net.py` (matriz SSRF, 20+ vectores).
- `tests/unit/test_rate_limit.py` (cota, expulsión, barrido).
- `tests/security/test_sessions.py` (cookie, CSRF, rotación, expiración, Origin).
- `tests/unit/test_sessions_repo.py`.

## Criterios de aceptación
- [x] AC-SEC-01 scope hermético con BM25/Qdrant/fallback caídos.
- [x] AC-SEC-02 `127.0.0.1.evil.com` y variantes rechazadas.
- [x] AC-SEC-03 `buckets <= max_keys` con 500 clientes.
- [x] AC-SEC-04 sin token en `localStorage`; CSRF obligatorio.
- [x] AC-SEC-05 mutación cross-site bloqueada con 403.

## Plan de implementación
1. `core/net.py` + validadores.
2. Corrección de scope en retrieval/chunks.
3. Rate limiter acotado.
4. Migración 003 + repositorio + rutas + deps.
5. Cliente frontend basado en sesión.
6. Pruebas y documentación.

## Dependencias
Ninguna nueva. SQLite existente.

## Rollback
- `git revert` del commit; la migración 003 es aditiva (no borra datos).
- Desactivar sesiones: usar `X-API-Token`; el token sigue soportado para CLI.
- `PARSER_*` y flags de retrieval se pueden desactivar por entorno.
