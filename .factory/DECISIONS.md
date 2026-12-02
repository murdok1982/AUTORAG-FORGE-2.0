# DECISIONS — Architecture Decision Records

## ADR-001 — Python 3.12 gestionado con `uv`
**Contexto:** el sistema tiene Python 3.14.10; varias ruedas (onnxruntime, algunas deps de Qdrant/OCR) no publican binarios para 3.14.
**Decisión:** fijar `requires-python = ">=3.12,<3.13"` y usar el intérprete 3.12 ya disponible vía `uv`.
**Consecuencia:** reproducibilidad y compatibilidad binaria; `uv sync` crea `.venv` aislado.

## ADR-002 — SQLite con repositorios explícitos (sin ORM)
**Contexto:** se permite SQLAlchemy 2.x o repositorios explícitos. El dominio es intensivo en SQL (FTS5, colas con leases, reconciliación).
**Decisión:** `sqlite3` + repositorios tipados + migraciones SQL versionadas.
**Consecuencia:** control total de transacciones y rendimiento; menos magia; tests directos. Se pierde autogeneración de modelos (no necesaria).

## ADR-003 — PyMuPDF como parser PDF primario; Docling opcional
**Contexto:** Docling exige >2 GB de dependencias (torch) y es muy lento sin GPU. PyMuPDF es nativo, rápido y conserva texto, imágenes, tablas y estructura.
**Decisión:** PyMuPDF implementado; `DoclingParser` se usa automáticamente si `docling` está instalado y `AUTORAG_PDF_ENGINE=docling`. `pymupdf4llm` opcional para Markdown.
**Consecuencia:** ingesta funcional y rápida en hardware modesto; se documenta la diferencia de calidad y cómo activar Docling.

## ADR-004 — Un único proceso propietario de Qdrant embebido
**Contexto:** Qdrant local no soporta escritores concurrentes multiproceso.
**Decisión:** uvicorn con 1 worker; jobs y reconciliación como tareas asyncio del mismo proceso; scripts fuerzan `--workers 1`.
**Consecuencia:** simplicidad y consistencia; escalado vía Qdrant server documentado.

## ADR-005 — Embeddings con degradación determinista
**Contexto:** Ollama no está instalado en el entorno de referencia y no puede asumirse.
**Decisión:** `OllamaEmbedder` (bge-m3/nomic) cuando está disponible; si no, `HashingEmbedder` determinista (char n-gramas 3-5, 512 dims, L2) etiquetado `hash-fallback-v1`. El índice guarda modelo y dimensión; el health y cada respuesta indican el motor usado.
**Consecuencia:** el sistema funciona sin IA generativa, con calidad semántica inferior y declarada; al instalar Ollama se reindexa a una colección versionada.

## ADR-006 — Respuesta extractiva cuando no hay LLM
**Contexto:** no se permite simular respuestas de un LLM.
**Decisión:** si Ollama no responde, `ExtractiveAnswerer` selecciona y ordena oraciones de los chunks recuperados, las cita y etiqueta `answer_engine="extractive_fallback"`, mostrando limitaciones. No inventa contenido.
**Consecuencia:** utilidad real sin modelo; transparencia total.

## ADR-007 — GraphRAG con extractor LLM + heurístico
**Decisión:** con Ollama se usa extracción JSON validada por Pydantic; sin Ollama, un extractor heurístico (frases capitalizadas, acrónimos, patrones causales/contradicción, co-ocurrencia) genera entidades/relaciones/claims con confianza menor y `extractor_model="heuristic-v1"`.
**Consecuencia:** grafo real y útil sin LLM; calidad declarada y regenerable al activar Ollama.

## ADR-008 — Sin autenticación multiusuario
**Contexto:** aplicación local monooperador; añadir cuentas aumenta superficie sin requisito.
**Decisión:** perímetro loopback + token admin opcional. Documentado en SPEC §2 y SECURITY_MODEL.
**Consecuencia:** despliegue simple; no apto para exposición en red sin proxy autenticado.

## ADR-009 — Frontend estático servido por FastAPI en producción
**Decisión:** Vite construye `frontend/dist`; FastAPI lo sirve con fallback SPA y cabeceras CSP. En desarrollo, Vite proxy `/api`.
**Consecuencia:** un solo puerto en operación; sin CORS en producción.

## ADR-010 — Node local en `tools/node`
**Contexto:** no hay Node instalado y no hay sudo.
**Decisión:** `scripts/install.sh` descarga Node LTS oficial a `tools/node` si `node` no existe; `PATH` se ajusta en scripts/Makefile.
**Consecuencia:** instalación reproducible sin privilegios.

## ADR-011 — Migraciones SQL propias
**Decisión:** runner lee `migrations/*.sql` ordenados, aplica en transacción y registra en `schema_migrations` con checksum.
**Consecuencia:** sin dependencia de Alembic; control total de FTS5 y triggers.

## ADR-012 — Backup con API SQLite + snapshot Qdrant
**Decisión:** `sqlite3.Connection.backup()` para consistencia WAL; Qdrant se snapshottea con la colección en modo lectura lógica (sin escrituras durante el backup, mutex del contenedor); manifiesto SHA-256 de cada artefacto. Restore solo a directorio aislado.
**Consecuencia:** backups consistentes y verificables; el servicio pausa la cola durante el snapshot.

## ADR-013 — Venv, Node y node_modules fuera de exFAT
**Contexto:** el repositorio se ejecutó en un volumen exFAT que no soporta symlinks ni permisos POSIX; `uv` y `npm` fallan al crear enlaces.
**Decisión:** `scripts/env.sh` aloja venv, Node y build del frontend en `$HOME/.local/share/autorag-forge`; `scripts/frontend.sh` sincroniza el código con rsync, ejecuta npm en ext4 y copia `dist` de vuelta al repo.
**Consecuencia:** instalación reproducible sin sudo; `frontend/dist` es un artefacto portable. Documentado en README/INSTALLATION y detectado por `doctor.sh`.

## ADR-014 — Upgrades de seguridad con breaking changes controlados
**Contexto:** la auditoría detectó HIGH/CRITICAL en Pillow, vitest/tinypool y MEDIUM en react-router/pytest.
**Decisión:** actualizar Pillow 13, pytest 9.2, vitest 5.1.2 + Vite 7 y react-router-dom 7.18.7; repetir suite completa, typecheck, build y E2E.
**Consecuencia:** 0 HIGH/CRITICAL en dependencias; 4 LOW de plugins Markdown aceptadas y documentadas. No se sacrifica verificabilidad.

## ADR-015 — Extracción GraphRAG heurística cuando no hay LLM
**Contexto:** sin Ollama no se puede depender de extracción JSON generativa.
**Decisión:** extractor heurístico determinista (frases capitalizadas, acrónimos, patrones causales/contradicción, claims) con confianza menor y `extractor_model=heuristic-v1`; el LLM se usa cuando está disponible y su salida se valida con Pydantic.
**Consecuencia:** el grafo es real y útil sin modelo; la UI declara el extractor y el usuario puede reprocesar al instalar Ollama.

## ADR-016 — Snapshot lógico de Qdrant en backups
**Contexto:** copiar los archivos de Qdrant embebido con el cliente activo puede ser inconsistente.
**Decisión:** el backup conserva SQLite (Backup API), documentos, assets y un JSONL de puntos (id/vector/payload). La restauración reproduce documentos/chunks/grafo y permite reindexar los vectores.
**Consecuencia:** backups verificables y restore aislado seguro; el reindexado es explícito y trazable.

## ADR-010 — Sesión administrativa con cookie HttpOnly en lugar de localStorage
**Contexto:** el token en `localStorage` es accesible a cualquier XSS y no es revocable.
**Decisión:** canjear el token por una sesión opaca guardada como hash, cookie HttpOnly + SameSite=Strict y CSRF de doble envío con cookie legible. Validar `Origin` en mutaciones. Mantener `X-API-Token` para CLI.
**Consecuencia:** la UI no persiste credenciales; requiere login por sesión. En HTTP loopback la cookie no es `Secure` (documentado); con https se activa automáticamente.

## ADR-011 — SSRF mediante parser de URL + ipaddress
**Contexto:** `startswith` aceptaba `127.0.0.1.evil.com`.
**Decisión:** `parse_loopback_url` valida esquema, credenciales, query, fragmento, barras invertidas, host loopback real con `ipaddress` y rango de puerto; Settings y OllamaClient lo aplican (defensa en profundidad).
**Consecuencia:** solo hosts loopback literales; no se aceptan nombres DNS locales que resuelvan a loopback (p. ej. `ollama.local`). Es una restricción deliberada.

## ADR-012 — Parsers en subproceso con rlimits POSIX
**Contexto:** parsers nativos procesan entradas hostiles; un cuelgue bloquea el worker.
**Decisión:** worker independiente (`python -m app.ingestion.parser_worker`) con RLIMIT_AS/CPU/NOFILE/FSIZE, timeout del padre y `killpg`; resultado JSON en temp privado. Sandbox activado por defecto y configurable.
**Consecuencia:** ~0,4 s de overhead por documento y memoria mínima de 3072 MB para OCR; no hay namespace de red (declarado).

## ADR-013 — Rate limiter acotado con expulsión
**Contexto:** el diccionario de buckets crecía sin límite.
**Decisión:** `max_keys` configurable, barrido cada 256 llamadas y expulsión de la clave más antigua al alcanzar la cota; métricas expuestas.
**Consecuencia:** con >10k claves activas se pierde el conteo de las más antiguas (trade-off explícito) pero la memoria queda acotada.

## ADR-014 — Métricas de evaluación léxicas, no juez LLM
**Contexto:** no hay API comercial ni presupuesto para un juez; inventar puntuaciones violaría el principio de evidencia.
**Decisión:** implementar fórmulas deterministas (context, groundedness, faithfulness, citas) documentadas como heurísticas; no presentar un LLM como juez.
**Consecuencia:** comparaciones reproducibles y baratas; requieren validación humana para conclusiones semánticas.

---

## ADR-V3-001 — Verificación de afirmaciones léxica, no NLI simulada

- **Contexto:** no hay modelo NLI local garantizado.
- **Decisión:** implementar tres niveles (fuente, integridad SHA-256, respaldo
  léxico) y etiquetar el nivel 3 como `lexical_overlap`.
- **Consecuencia:** una afirmación sin respaldo queda `INSUFFICIENT_EVIDENCE`;
  no se presenta una heurística como probabilidad de verdad.

## ADR-V3-002 — Planner heurístico sin cambios de pesos no medidos

- **Contexto:** el prompt pide recuperación adaptativa.
- **Decisión:** seleccionar etapas (rerank, vecinos, grafo, candidatos) por
  intención/complejidad, manteniendo los pesos configurados.
- **Consecuencia:** decisiones auditables y reproducibles; las mejoras de pesos
  requieren experimento en Evaluation Lab.

## ADR-V3-003 — Registro de artefactos inmutable

- **Contexto:** modelos, parsers e índices cambian y deben poder auditarse.
- **Decisión:** identidad `(kind, name, version)` con checksum; colisión de
  configuración devuelve 409; activación/rollback por historial.
- **Consecuencia:** cambiar configuración exige versión nueva; activar
  embeddings de otra dimensión marca `requires_reindex` pero no reindexa solo.

## ADR-V3-004 — La memoria no es evidencia

- **Contexto:** el prompt pide memoria persistente.
- **Decisión:** memoria con `provenance.source` obligatorio, TTL y auditoría;
  nunca se inyecta en el prompt ni se trata como verdad documental.
- **Consecuencia:** el histórico de consultas y feedback es consultable, pero la
  evidencia original siempre prevalece.

## ADR-V3-005 — Supervisor multiagente determinista

- **Contexto:** se pide orquestación multiagente sin bucles infinitos.
- **Decisión:** seis agentes sin ciclos, presupuesto de pasos y control de
  calidad que solo agrega resultados; seguridad bloquea la entrega.
- **Consecuencia:** la traza es explicable y testeable; el routing de modelos
  por rol queda como evolución futura.
