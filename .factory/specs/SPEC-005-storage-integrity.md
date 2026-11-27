# SPEC-005 — Storage Integrity

## Problema
La base y los índices ya usaban WAL/outbox, pero faltaba elevar la integridad a nivel de operación: detección de symlinks, límites de compresión/XML y trazabilidad de restauraciones.

## Objetivo
Mantener SQLite como fuente de verdad con índices reconstruibles, validación estricta de archivos y restauración verificable.

## Estado actual
`IMPLEMENTED` + `VERIFIED` en lo esencial: migraciones 001–004, FTS5, outbox, reconciliación, backup/restore, integridad.

## Comportamiento esperado
- `PRAGMA integrity_check` = ok; FTS5 sincronizado por triggers; outbox pendiente = 0 tras pipeline.
- Archivos: magic bytes, tamaño, ratio, entradas ZIP, rutas internas, cifrado y XML sin entidades.
- Symlinks rechazados como documentos.
- Copias inmutables por SHA-256 con permisos 0400 cuando el FS lo permite.
- Backups con manifiesto y verificación de hashes; restore aislado.
- Migraciones versionadas con checksum; nunca se reescribe una migración aplicada.

## Requisitos funcionales
1. `validate_upload` rechaza symlink y contenedores peligrosos.
2. `store_immutable_copy` idempotente.
3. `/system/integrity` reporta SQLite/FTS/Qdrant/outbox.
4. `003_admin_sessions` y `004_metric_samples` son aditivas.
5. Historial de métricas acotado a 5000 muestras.

## Requisitos no funcionales
- Sin pérdida de datos en migraciones.
- Qdrant reconstruible desde SQLite.
- Backups sin secretos ni `.env`.

## Contratos
`GET /system/integrity`, `POST /maintenance/{reconcile,backup,restore,vacuum}`.

## Modelo de datos
Nuevas tablas: `admin_sessions`, `metric_samples`. El resto se preserva.

## Riesgos
- exFAT no soporta permisos POSIX: se declara y se usa `chmod` best-effort.
- Restaurar un backup antiguo puede requerir replay de migraciones aditivas.

## Pruebas
`tests/unit/test_security_utils.py`, `tests/security/test_file_security.py`, `tests/integration/test_indexing.py`, `tests/integration/test_backup.py`, `tests/unit/test_migrations.py`.

## Criterios de aceptación
- [x] AC-STO-01 ZIP traversal/XXE/bomba rechazados.
- [x] AC-STO-02 symlink rechazado.
- [x] AC-STO-03 outbox reconciliado y FTS consistente.
- [x] AC-STO-04 backup/restore verificado.
- [x] AC-STO-05 migraciones idempotentes.

## Plan de implementación
Endurecer validadores + pruebas + documentación de límites.

## Dependencias
SPEC-001.

## Rollback
Migraciones aditivas; `git revert` y restaurar backup previo.
