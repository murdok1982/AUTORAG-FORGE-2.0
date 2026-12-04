# RELEASE READINESS — AUTORAG-FORGE 3.0

- **Fecha:** 2026-12-04
- **Commit de referencia:** rama `hardening/security-p0-p1` posterior a V4-001…V4-008
- **Modo de despliegue autorizado:** local, monooperador, `127.0.0.1`.
- **Veredicto:** **CONDITIONAL — no release de producción todavía**.

## 1. Criterios de salida

| # | Criterio | Estado | Evidencia / brecha |
|---|---|---|---|
| 1 | Todas las tareas del backlog verificadas | **NO** | V4-009…V4-015 pendientes; backlog histórico inconsistente. |
| 2 | Cada AC con prueba ejecutada | **PARCIAL** | Matriz de trazabilidad; IDs duplicados y referencias antiguas. |
| 3 | 0 errores de compilación/tipos/lint | **SÍ** | `ruff`, `mypy`, `tsc`, ESLint, build. |
| 4 | UI revisada (responsive, estados, tokens) | **PARCIAL** | 7 vistas y 30 Vitest; falta auditoría visual formal. |
| 5 | Seguridad: 0 CRITICAL/HIGH | **PENDIENTE RE-AUDITORÍA** | Auditoría 2026-11-27 previa a V4; hay código nuevo. |
| 6 | README con instalación, env y ejecución | **SÍ** | `README.md`, `docs/INSTALLATION.md`. |
| 7 | Backup/restore probado | **SÍ** | `tests/integration/test_backup.py`. |
| 8 | Cobertura ≥ 90 % | **NO** | 87 % medido; `citations` 90 %, `claims` 98 %, `validation` 94 %. |
| 9 | Rendimiento ≥ 250k chunks | **NO** | Medido hasta 100k; 250k/500k/1M pendientes. |
| 10 | Multimodal audio/vídeo | **NO** | Solo PDF/imágenes/OCR/VLM opcional. |

## 1.1 Evidencia final V4 ejecutada

| Comprobación | Resultado |
|---|---|
| Backend | **459 passed**, 1 warning |
| Cobertura | **87 %** (8533 stmts, 1133 miss) |
| Módulos críticos | `citations.py` 90 %, `claims.py` 98 %, `vector/validation.py` 94 %, `pipeline/indexing.py` 89 % |
| Frontend | **31 Vitest passed**, typecheck/lint/build OK |
| Backend lint/tipos | `ruff` y `mypy` limpios |
| `pip-audit` | 0 vulnerabilidades |
| `npm audit` | 0 critical / 0 high / 4 low (KaTeX) |
| Migraciones | 001…011 aplicadas e idempotentes |

## 2. Garantías que sí se pueden afirmar

- Ingesta y pipeline de 9 etapas con sandbox de subproceso y límites.
- SQLite WAL + FTS5, Qdrant local y outbox con leases/backoff/DLQ.
- Reindexación atómica con historial de generaciones y rollback.
- Citas con verificación separada de fuente, SHA-256, extracto, páginas,
  sección y scope, con motivo de rechazo persistido.
- Claims con estados canónicos y segunda evaluación determinista.
- Scope hermético en BM25, vector, fallback, vecinos, grafo y citas.
- Backup con manifiesto SHA-256 y restauración aislada verificada.
- Frontend compila, pasa ESLint y 30 pruebas Vitest.

## 3. Riesgos residuales que bloquean el release

| ID | Riesgo | Severidad | Acción |
|---|---|---|---|
| RR-01 | IDs AC duplicados y backlog inconsistente | ALTA | V4-009 |
| RR-02 | Cobertura 87 % < 90 % | MEDIA | V4-010 |
| RR-03 | Sin benchmark > 100k chunks | MEDIA | V4-011 |
| RR-04 | Contradicciones temporales semánticas no detectadas | MEDIA | V4-012 |
| RR-05 | Multimodal audio/vídeo ausente | MEDIA | V4-013 |
| RR-06 | Respaldo semántico sin NLI real | MEDIA | V4-014 (declarado) |
| RR-07 | Auditoría AppSec formal de V4 incompleta (pip/npm y suite sí ejecutados) | MEDIA | V4-015 |
| RR-08 | Sin cifrado en reposo | MEDIA | Aceptado con LUKS/ext4; documentar |

## 4. Condiciones para declarar APPROVED

1. Ejecutar suite completa backend/frontend y dejar evidencia adjunta.
2. Re-ejecutar `pip-audit`, `npm audit` y pruebas adversariales sobre V4.
3. Corregir IDs AC y referencias de `TASKS.md`.
4. Alcanzar cobertura ≥ 90 % o registrar una excepción aprobada.
5. Medir 250k/500k/1M o declarar el límite operativo exacto.
6. Revisar visualmente las 7 vistas en 375/768/1440 px.

Mientras cualquiera de los puntos 1–6 permanezca abierto, el veredicto es
**CONDITIONAL** y no debe presentarse como producción.
