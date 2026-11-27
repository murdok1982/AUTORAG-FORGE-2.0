# SPEC-004 — Ingestion Isolation

## Problema
Los parsers (PyMuPDF, ebooklib, python-docx, Pillow, RapidOCR) procesaban documentos no confiables dentro del proceso de la API. Un PDF/EPUB malicioso podía agotar CPU/RAM o bloquear el event loop/worker.

## Objetivo
Aislar el parsing en un subproceso con límites de recursos, timeout y limpieza, manteniendo la funcionalidad de los 6 formatos y OCR.

## Estado actual
`IMPLEMENTED` + `TESTED` + `VERIFIED` (TXT y timeout en suite; E2E Markdown; parseo directo de los 6 formatos en suite existente).

## Comportamiento esperado
- `PARSER_SANDBOX_ENABLED=true` por defecto: el pipeline invoca `python -m app.ingestion.parser_worker`.
- Límites: `RLIMIT_AS` (`PARSER_MEMORY_LIMIT_MB`, por defecto 3072), `RLIMIT_CPU`, `RLIMIT_NOFILE`, `RLIMIT_FSIZE`.
- Timeout del padre (`PARSER_TIMEOUT_SECONDS`) con `killpg(SIGKILL)`.
- Directorio temporal privado bajo `storage/tmp`, `HOME` aislado, entorno mínimo, sin secretos.
- Salida JSON acotada (256 MB) y limpieza garantizada.
- Límite de páginas PDF (`MAX_PDF_PAGES`, 5000).

## Requisitos funcionales
1. `parser_worker` aplica límites antes de importar librerías pesadas.
2. `parse_in_sandbox` valida código de salida, errores y tamaño.
3. Fallback consciente: si se desactiva el sandbox, se registra warning.
4. `/system/security` declara el estado del sandbox.

## Requisitos no funcionales
- Sin Docker/namespaces privilegiados; recursos POSIX estándar.
- Sin escritura fuera de `storage/`.
- Compatible con exFAT (temporales en el volumen configurado).

## Contratos
`parse_in_sandbox(fmt, path, original_name, settings) -> ParsedDocument`; errores como `ParseError` saneado.

## Modelo de datos
Sin cambios. `ParsedDocument` serializado a JSON con assets base64.

## Riesgos
- Límite de memoria bajo puede hacer fallar OCR (se midió: 2048 MB bloquea onnxruntime; 3072 MB funciona). Documentado y configurable.
- `RLIMIT_AS` no cubre todos los recursos (I/O, red); el niño no recibe red por diseño de la app, pero no hay namespace de red. Se documenta como limitación.
- Coste de arranque del subproceso (~0.4 s por documento).

## Pruebas
`tests/security/test_parser_sandbox.py` (parseo real, timeout, fallo controlado), `tests/e2e/test_formats.py`, `tests/integration/test_queue.py`.

## Criterios de aceptación
- [x] AC-ING-01 parsing aislado con resultado idéntico.
- [x] AC-ING-02 timeout mata el grupo y limpia temporales.
- [x] AC-ING-03 error del worker no expone stack trace al cliente.
- [x] AC-ING-04 PDF > MAX_PDF_PAGES rechazado.

## Plan de implementación
Worker + sandbox + integración pipeline + pruebas + documentación.

## Dependencias
SPEC-001 (configuración segura).

## Rollback
`PARSER_SANDBOX_ENABLED=false` (se registra warning). Código reversible.
