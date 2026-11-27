# Operaciones — AutoRAG-Forge 2.0

## 1. Ciclo de vida

```bash
make install        # una vez (o tras actualizar dependencias)
./scripts/start.sh  # arranca API + frontend compilado
./scripts/status.sh # salud
./scripts/stop.sh   # parada limpia
```

- Un único proceso uvicorn (1 worker) es propietario de Qdrant embebido. **Nunca** arranques dos instancias sobre el mismo `storage/qdrant_db`.
- PID y logs viven en `$AUTORAG_STORAGE_DIR` (por defecto `storage/`).
- `start.sh` espera a `/api/v1/system/health` antes de devolver el control.

## 2. Configuración

`.env` (raíz del repo) o variables de entorno. Ver `.env.example`.

Cambios en caliente desde **Control → Modelos y configuración**:

- Perfil de recursos (ECO/BALANCED/PERFORMANCE/MANUAL).
- Top-K, OCR, VLM.
- Modelos de chat/embeddings/VLM/reranker (validados contra Ollama).

Cambios que requieren reinicio: host, puerto, rutas de almacenamiento, límites de cola, token.

## 3. Backups

### Crear

UI: **Control → Mantenimiento → Crear backup** (verifica automáticamente).

CLI/API:

```bash
./scripts/backup.sh
# o
curl -X POST http://127.0.0.1:8000/api/v1/maintenance/backup \
  -H 'Content-Type: application/json' -d '{"verify": true}' | jq
```

Contenido del backup (`storage/backups/<id>/`):

```text
app.db                 # copia consistente (Backup API, sin WAL activo)
library/               # documentos inmutables
assets/                # figuras por SHA-256
qdrant/chunks.jsonl    # snapshot lógico de vectores
config.json            # versión de embeddings, colección, settings
manifest.json          # hashes SHA-256, tamaños, conteos, integridad
```

El servicio pausa la cola y espera a que no haya jobs `running` antes del snapshot.

### Verificar

```bash
curl -s http://127.0.0.1:8000/api/v1/maintenance/backups | jq
curl -s http://127.0.0.1:8000/api/v1/maintenance/backups/<id> | jq .verification
```

### Restaurar (aislado)

```bash
./scripts/restore.sh <backup_id> mi-restauracion
```

- Destino: `storage/backups/restore/mi-restauracion/`.
- Nunca sobrescribe la instalación activa.
- Verifica hashes, integridad SQLite y reproduce documentos/chunks/grafo.
- Los vectores se conservan como JSONL; para reutilizarlos en una instalación nueva, reindexa.

### Política recomendada

- Backup antes de: cambio de modelo de embeddings, reindexado masivo, borrado de documentos, actualización.
- Conserva al menos 3 generaciones; copia los backups a otro disco.
- Prueba una restauración mensual en un directorio aislado.

## 4. Mantenimiento

| Acción | Cuándo | Efecto |
| --- | --- | --- |
| Reconciliar índices | Tras errores o dudas de consistencia | Aplica outbox, reconstruye FTS, reporta conteos |
| Reindexar corpus | Cambio de embeddings o corrupción vectorial | Reembebe y reemplaza puntos |
| Reconstruir grafo | Tras importaciones grandes o cambios de extractor | Comunidades + índice maestro |
| Vacuum | Crecimiento de DB/borrados | Compacta SQLite |
| Diagnóstico | Incidencia | ZIP con health/config/logs redactados |

```bash
curl -X POST http://127.0.0.1:8000/api/v1/maintenance/reconcile | jq
curl -X POST http://127.0.0.1:8000/api/v1/maintenance/reindex \
  -H 'Content-Type: application/json' -d '{"limit_documents": 50}' | jq
curl -X POST http://127.0.0.1:8000/api/v1/maintenance/rebuild-graph | jq
```

## 5. Cambio de modelo de embeddings

1. Instala el modelo en Ollama (`ollama pull bge-m3`).
2. **Control → Modelos → Descubrir**.
3. Selecciona embeddings y guarda (la UI avisa de reindexado).
4. **Reindexar corpus**.
5. Verifica integridad: SQLite = FTS = Qdrant.
6. La colección anterior permanece en `index_versions` para rollback.

Nunca se cambia el modelo de forma silenciosa. Si Ollama no está disponible, la API rechaza el cambio (422).

## 6. Monitorización

- `GET /api/v1/system/health` (motores, embeddings, outbox, DLQ).
- `GET /api/v1/system/dashboard` (métricas agregadas).
- `GET /api/v1/system/integrity` (consistencia).
- `GET /api/v1/system/logs?lines=200` (redactado).
- WebSocket `/api/v1/ws` para eventos de jobs/ingesta.
- `./scripts/status.sh` para una vista rápida.

Indicadores de alerta:

- `qdrant: degraded` o `ollama: unavailable` prolongado.
- `outbox.pending_total` creciendo.
- `dead_letters` > 0.
- RAM disponible < 1 GB (backpressure).
- Disco < 1 GB.

## 7. Logs

- `storage/logs/app.log` (JSON, rotación 5 MB × 3).
- `storage/logs/server.log` (stdout de uvicorn cuando se usa `start.sh`).
- Redacción automática de secretos y rutas personales.
- No contienen el texto completo de documentos.

## 8. Actualización

```bash
./scripts/stop.sh
./scripts/update.sh   # git pull --ff-only, uv sync, npm install, build, verificación
./scripts/start.sh
```

Antes de actualizar: crea backup y revisa `.factory/ITERATION_LOG.md`/`CHANGELOG` si existe. Las migraciones SQL se aplican al arrancar y son idempotentes; nunca edites una migración ya aplicada (crea una nueva).

## 9. Recuperación ante desastres

1. Detén el servicio.
2. Conserva `storage/logs/` y una copia del estado actual.
3. Verifica el backup elegido (`/maintenance/backups/{id}` o CLI `verify`).
4. Restaura en un directorio aislado y valida `restore-report.json`.
5. Si es correcto, sustituye `storage/` por el contenido restaurado **con el servicio detenido** (operación manual, fuera de la API).
6. Arranca y ejecuta reconciliación/reindexado si cambiaron embeddings.
7. Registra el incidente en la auditoría y en la documentación.

## 10. Seguridad operativa

- No expongas la API en `0.0.0.0` sin proxy autenticado y TLS.
- Define `AUTORAG_API_TOKEN` si hay otros usuarios en la máquina.
- Mantén el SO y dependencias actualizados (`make audit`).
- Usa un volumen ext4 con permisos 0700 para bibliotecas sensibles; exFAT no aplica permisos.
- Ejecuta como usuario sin privilegios; nunca como root.
- Revisa `audit_log` tras operaciones administrativas.

## 11. Capacidad y escalado

- Por defecto 1 job y 1 llamada LLM simultánea; ajusta según RAM/GPU.
- Perfil PERFORMANCE sube lotes y jobs; solo si hay recursos.
- Para >100k chunks, considera Qdrant en modo servidor local (mismo host) y más workers; el adaptador está aislado en `app/vector/store.py`.
- Para >1M chunks, sharding por colección y SQLite con `mmap_size`.

## 12. Comandos útiles

```bash
# Salud y diagnóstico
curl -s http://127.0.0.1:8000/api/v1/system/health | jq
./scripts/doctor.sh --json | jq

# Jobs
curl -s http://127.0.0.1:8000/api/v1/jobs/stats | jq
curl -s http://127.0.0.1:8000/api/v1/maintenance/dlq | jq

# Backup / restore
./scripts/backup.sh
./scripts/restore.sh 20261127T193000Z prueba

# Tests y auditoría (desarrollo)
cd backend && uv run pytest -q
make audit
```
