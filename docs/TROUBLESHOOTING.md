# Troubleshooting — AutoRAG-Forge 2.0

Primero: `./scripts/doctor.sh --json` y `curl -s http://127.0.0.1:8000/api/v1/system/health | jq`.

## Arranque y entorno

| Síntoma | Causa probable | Solución |
| --- | --- | --- |
| `uv: command not found` | PATH | `export PATH="$HOME/.local/bin:$PATH"` |
| `failed to symlink ... Operation not permitted` | venv en exFAT | Usa `scripts/env.sh` con `AUTORAG_VENV` en ext4 |
| `npm ERR! EPERM symlink` | `node_modules` en exFAT | `bash scripts/frontend.sh install` (build en ext4) |
| `API no responde` | proceso parado / puerto ocupado | `./scripts/status.sh`; revisa `storage/logs/server.log`; `ss -ltnp \| grep 8000` |
| `Address already in use` | otra instancia | `./scripts/stop.sh`; no ejecutes dos uvicorn sobre el mismo storage |
| `Timeout esperando la API` | arranque lento/Qdrant bloqueado | Revisa el log; espera; comprueba que no haya otro proceso usando `storage/qdrant_db` |
| `frontend no compilado` en `/` | falta `frontend/dist` | `bash scripts/frontend.sh build` |
| La UI carga sin estilos | assets no servidos | Rebuild; comprueba `/assets/...` y CSP en consola |
| `node: command not found` | Node no instalado | `bash scripts/install.sh` o añade `$AUTORAG_NODE_HOME/bin` al PATH |

## Ingesta

| Síntoma | Causa | Solución |
| --- | --- | --- |
| `UNSUPPORTED_MEDIA` (415) | magic bytes/extensión no coinciden | Verifica el archivo real; no renombres extensiones |
| `PAYLOAD_TOO_LARGE` (413) | tamaño o ratio de compresión | Ajusta `MAX_FILE_SIZE_MB`/`MAX_DECOMPRESSION_RATIO` o reduce el archivo |
| `VALIDATION_ERROR` (422) en EPUB/DOCX | ZIP con rutas `..` o XML con entidades | Reexporta el archivo desde una fuente confiable |
| Documento `QUEUED` eternamente | worker parado/backpressure | `Control → Worker`; revisa RAM/disco; reinicia |
| Documento `ERROR`: «no contiene texto extraíble» | PDF escaneado sin OCR o PDF vacío | Activa OCR; comprueba `Control → Motores → OCR`; verifica el PDF |
| OCR lento | CPU sin GPU | Normal; reduce páginas o usa un equipo con más CPU. OCR es selectivo |
| Etapa `INDEX` falla | Qdrant/embeddings | Revisa health; `Reconciliar índices`; reindexa |
| Etapa `MASTER_INDEX` falla por integridad | outbox pendiente o conteos distintos | `Reconciliar índices`; reindexa; reintenta el job |
| Duplicado inesperado | mismo SHA-256 | Es correcto: el sistema deduplica por contenido, no por nombre |

## Cola y jobs

| Síntoma | Causa | Solución |
| --- | --- | --- |
| Job en `dead` | superó reintentos | Revisa el error, corrige la causa y usa **Reintentar** |
| `dead_letters` crece | fallo persistente | `GET /maintenance/dlq`; corrige y reintenta |
| Cancelación no inmediata | cooperativa | Se aplica en el siguiente checkpoint/etapa |
| Job reanudado repite parsing | versión de parser distinta o checkpoint perdido | Normal si cambió el parser; si no, revisa `job_stages` |
| Dos workers procesan lo mismo | no debería ocurrir (claim atómico) | Verifica que solo hay un proceso/worker; reinicia |

## IA local / Ollama

| Síntoma | Causa | Solución |
| --- | --- | --- |
| `ollama: unavailable` | servicio parado o URL incorrecta | `ollama serve`; `OLLAMA_BASE_URL` debe ser loopback |
| Respuestas «Extractivo» | sin modelo de chat | Instala `qwen2.5:14b`; Descubrir; selecciona y guarda |
| Embeddings `hash` | sin modelo de embeddings | Instala `bge-m3`; Descubrir; selecciona; **reindexa** |
| Cambio de modelo 422 | modelo no instalado | Descubre modelos y elige uno de la lista |
| Cambio de embeddings sin efecto en búsquedas | índice antiguo | **Reindexar corpus** y verificar integridad |
| Timeout de Ollama | modelo grande/RAM insuficiente | Usa un modelo menor, perfil ECO, revisa RAM |
| VRAM `null` | plataforma sin `nvidia-smi` | Limitación declarada; usa perfil CPU |

## Retrieval / chat

| Síntoma | Causa | Solución |
| --- | --- | --- |
| «No hay información suficiente» | sin evidencia o scope vacío | Reformula, amplía scope, importa documentos |
| Citas vacías | sin chunks recuperados | Verifica índice y BM25; reconcilia |
| «cita no verificada» | el modelo inventó un identificador | Comportamiento correcto; la cita se descarta |
| Cobertura baja | pregunta muy específica | Usa GraphRAG, amplía documentos o reformula |
| Respuesta lenta | Ollama grande | Modelo menor/perfil ECO; revisa latencia en health |
| Streaming se corta | proxy/timeout/red local | Usa loopback directo; revisa logs; reintenta |

## Grafo e índice

| Síntoma | Causa | Solución |
| --- | --- | --- |
| Grafo vacío | sin entidades extraídas | Revisa que el documento tenga texto; reprocesa; con Ollama mejora la extracción |
| Pocas entidades | extractor heurístico | Instala Ollama o reprocesa con contenido más explícito |
| Comunidades no actualizadas | etapa MASTER_INDEX no ejecutada | **Reconstruir grafo** |
| Entidad duplicada | alias no resuelto | Usa **Fusionar** y verifica; es reversible |
| Contradicciones vacías | sin pares de claims relacionados | Importa documentos con temas compartidos y ejecuta análisis cruzado |

## Frontend

| Síntoma | Causa | Solución |
| --- | --- | --- |
| «No se pudo contactar con la API local» | backend parado | `./scripts/start.sh`; revisa `VITE` proxy en desarrollo |
| 401 en acciones admin | token no configurado en el navegador | Control → Token; guarda el mismo `AUTORAG_API_TOKEN` |
| 429 | rate limit | Espera `Retry-After`; ajusta el límite si es legítimo |
| Tabla/visor vacío | página sin texto | Prueba otra página; revisa chunks en la ficha |
| Gráfico no renderiza | sin nodos | Importa/procesa documentos; revisa consola |
| Cambios no visibles en dev | Vite sincroniza desde el repo | `make frontend-dev`; espera el sync (1 s) |

## Backups

| Síntoma | Causa | Solución |
| --- | --- | --- |
| «backup no es íntegro» | archivo modificado/hash distinto | Descarta ese backup; crea uno nuevo |
| Restore 422 | destino inválido o backup corrupto | Usa un nombre simple; verifica el backup |
| Restore no reproduce vectores | snapshot lógico | Reindexa el corpus restaurado |
| Backup lento | biblioteca grande | Normal; se pausa la cola para consistencia |

## Diagnóstico avanzado

```bash
# Estado completo
curl -s http://127.0.0.1:8000/api/v1/system/health | jq
curl -s http://127.0.0.1:8000/api/v1/system/integrity | jq

# Logs
tail -n 100 storage/logs/app.log
tail -n 100 storage/logs/server.log

# SQLite
sqlite3 storage/app.db "PRAGMA integrity_check;"
sqlite3 storage/app.db "SELECT status, COUNT(*) FROM jobs GROUP BY status;"
sqlite3 storage/app.db "SELECT stage, status, error FROM job_stages ORDER BY started_at DESC LIMIT 20;"

# Qdrant (metadatos)
ls -la storage/qdrant_db

# Procesos
ps aux | grep -E "uvicorn|vite" | grep -v grep

# Tests rápidos
cd backend && uv run pytest -q tests/unit tests/integration
```

Si nada funciona: crea un backup (si es posible), exporta diagnósticos y adjunta health + logs redactados al reporte. No compartas documentos privados.
