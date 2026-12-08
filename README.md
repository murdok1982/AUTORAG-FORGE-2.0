<!-- MRDK-README-NOTICE -->
> **MuRDoK · Aviso comercial** — Licencia detectada: **MIT**.  
> Para licencias comerciales, soporte, despliegue privado o autorización: **gustavolobatoclara@gmail.com** · **+34 744 641 369**.  
> La licencia MIT permite uso comercial con sus condiciones; este aviso ofrece contacto para aportaciones, soporte y servicios.  
> Este aviso no sustituye la licencia del repositorio ni los derechos de terceros.

---

# AutoRAG-Forge 3.0

### Autonomous Local Knowledge Intelligence Engine

**Convierte una biblioteca privada en conocimiento conectado, consultable y verificable — 100 % en tu máquina.**

`Python 3.12` · `FastAPI` · `SQLite + FTS5` · `Qdrant local` · `Ollama` · `React 18 + TypeScript` · `Cytoscape.js` · **sin Docker · sin cloud · sin telemetría**

Repositorio: <https://github.com/murdok1982/AUTORAG-FORGE-2.0>

---

## Qué es

AutoRAG-Forge 3.0 es una plataforma de inteligencia documental que importa bibliotecas completas (PDF digital y escaneado, EPUB, DOCX, TXT, Markdown, HTML, CSV, JSON, XML, XLSX y PPTX), comprende su contenido, lo indexa de forma híbrida (léxica + vectorial), construye un grafo de entidades/relaciones/afirmaciones y responde preguntas con **citas verificables contra fragmentos reales y afirmaciones con estado de respaldo explícito**.

No es una demo ni un conjunto de pantallas: es un producto operativo con una cola persistente reanudable, versionado de índices, evaluación RAG, backup/restore probado y una interfaz profesional conectada exclusivamente a la API real. La evolución 3.0 añade razonamiento por afirmaciones, planner adaptativo, registro de artefactos, memoria auditable y parsers estructurados.

> **Principio rector:** cada funcionalidad anunciada está implementada, conectada, probada y documentada. Si falta una capacidad (por ejemplo, Ollama), el sistema lo declara y degrada con una alternativa real — nunca simula resultados.

---

## Capturas

| Dashboard | Biblioteca |
| --- | --- |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Biblioteca](docs/screenshots/library.png) |

| Knowledge Chat con citas | Grafo de conocimiento |
| --- | --- |
| ![Chat](docs/screenshots/chat.png) | ![Grafo](docs/screenshots/graph.png) |

| Ficha documental | Visor |
| --- | --- |
| ![Ficha](docs/screenshots/document-summary.png) | ![Visor](docs/screenshots/document-viewer.png) |

| Índice maestro | Control del sistema |
| --- | --- |
| ![Índice maestro](docs/screenshots/master-index.png) | ![Sistema](docs/screenshots/system-control.png) |

---

## Funcionalidades

### Seis motores independientes

| Motor | Qué hace |
| --- | --- |
| **01 · Ingestión** | Validación por magic bytes, SHA-256, deduplicación, copia inmutable, parsers PDF/EPUB/DOCX/TXT/MD, OCR selectivo (RapidOCR), extracción de figuras y VLM opcional. |
| **02 · Indexación** | Chunking semántico con procedencia completa, embeddings locales validados, Qdrant embebido, FTS5/BM25, outbox con leases/backoff/DLQ, reindexación atómica con historial y reconciliación. |
| **03 · Grafo** | Entidades tipadas, relaciones, claims, resolución con alias, comunidades, centralidad, puentes y cross-linking interdocumental. |
| **04 · Reasoning** | RAG híbrido (BM25 + vectorial + RRF), GraphRAG, análisis de contradicciones, consultas con scope, streaming SSE y citas revalidadas. |
| **05 · Evaluación** | Recall@K, Precision@K, MRR, nDCG, calidad de citas, datasets sintéticos/importados y benchmarks comparables. |
| **06 · Orquestador** | Cola SQLite con leases, heartbeats, checkpoints, reintentos con backoff, DLQ, cancelación cooperativa, watcher de inbox y perfiles de recursos. |

### Interfaz profesional (7 vistas + detalle)

- **Dashboard** — documentos, chunks, entidades, comunidades, consultas, jobs, motores, recursos, actividad.
- **Centro de ingesta** — drag & drop múltiple, progreso por las 9 etapas, logs, cancelar, reintentar, reprocesar, escanear inbox.
- **Knowledge Chat** — streaming real, cuatro modos, scope por libros, historial, Markdown/tablas/fórmulas, citas clicables y panel de fuentes.
- **Biblioteca** — filtros, fichas documentales, visor PDF/texto por página, resúmenes, entidades, conexiones, glosario, dossier Markdown.
- **Grafo** — Cytoscape.js con zoom/pan, búsqueda, filtros por tipo/relación/comunidad, vecindarios de 1–2 saltos, inspector con evidencia y caminos.
- **Índice maestro** — temas, subtemas, entidades puente, contradicciones, autores y exploración por temática.
- **Evaluación** — generación de datasets, ejecución, métricas por consulta y comparación entre benchmarks.
- **Control del sistema** — salud de motores, modelos, recursos, integridad, mantenimiento, backups/restore, logs y diagnósticos.

### Evolución 3.0 (implementada y probada)

| Motor / capacidad | Estado | Evidencia |
| --- | --- | --- |
| **04 · Adaptive Retrieval** | Planner determinista con intención, complejidad y etapas justificadas | `backend/app/rag/planner.py`, 12 pruebas |
| **05 · Evidence Reasoning** | Claims con `SUPPORTED`, `PARTIALLY_SUPPORTED`, `CONTRADICTED`, `INSUFFICIENT_EVIDENCE` y `UNVERIFIED`; segunda evaluación y registro de decisión | `backend/app/rag/claims.py`, 16 pruebas |
| **04 · Citation Integrity** | Verificación separada de fuente, SHA-256, extracto, páginas, sección y scope; motivo de rechazo persistido | `citations.py`, migración 009, 23 pruebas |
| **02 · Atomic Reindex** | Swap transaccional, historial de generaciones, rollback y poda | `chunks.py`, migración 011, 4 pruebas |
| **06 · Resilient Outbox** | Idempotencia, leases, backoff con jitter y DLQ | `indexing.py`, migración 010, 6 pruebas |
| **07 · Multimodal (texto estructurado)** | HTML, CSV, JSON, XML, XLSX y PPTX con límites y detección por contenido | `parsers/structured.py`, 16 pruebas |
| **10 · Memory & Evolution** | Memoria con procedencia, TTL y auditoría; no se usa como evidencia | migración 006, 10 pruebas |
| **12 · Model & Index Registry** | Artefactos inmutables por checksum, activación y rollback | migración 005, 9 pruebas |
| **06 · Multi-Agent Orchestrator** | Supervisor determinista con bloqueo por fallo de scope | `rag/agents.py`, 9 pruebas |
| **02 · Adaptive Chunking** | Perfiles por formato, densidad y presupuesto de contexto | `chunking_policy.py`, 8 pruebas |
| **SDK y SBOM** | Cliente Python loopback y SBOM CycloneDX local | `app/sdk`, `app/security/sbom.py` |
| **03 · Temporal Graph** | Intervalos de validez, consultas `as_of` e historial de entidad | migración 008, 4 pruebas |

Estados honestos: el respaldo semántico de claims es **léxico y de bigramas** (`lexical_overlap+bigram`), no un modelo NLI; la expansión GraphRAG sigue limitada a dos saltos; y la cobertura global se mide en `.factory/BASELINE_AUDIT.md` (no se declara 90 % sin alcanzarlo). Ver `.factory/AUDIT_V3.md`, `.factory/BASELINE_AUDIT.md` y `.factory/TECHNICAL_DEBT.md`.

### Seguridad por diseño

- Bind `127.0.0.1` por defecto, CORS explícito, CSP, `X-Frame-Options`, `nosniff`, rate limiting con `429`/`Retry-After`.
- Validación de archivos: magic bytes, tamaño, ratio de descompresión, anti ZIP bomb, anti path traversal, XML sin entidades externas.
- Prompt injection: los documentos se tratan como **datos no confiables**, sin herramientas ni efectos secundarios.
- Citas verificadas contra documento, versión, `chunks.content`, **SHA-256**, extracto literal, páginas, sección y scope; las citas inventadas o manipuladas se descartan, se reportan y conservan su `rejection_code`.
- **Scope hermético:** BM25, Qdrant, fallback léxico, expansión de vecinos y GraphRAG no pueden devolver documentos fuera del ámbito seleccionado (probado con dos corpus y motores caídos).
- SSRF bloqueado con parser de URL + `ipaddress`: solo loopback real, sin credenciales/query/fragmento; `127.0.0.1.evil.com` se rechaza. El único destino saliente es Ollama local.
- **Sesión administrativa** con cookie HttpOnly + SameSite=Strict, CSRF de doble envío, expiración, rotación y revocación. El token nunca se guarda en `localStorage`; las mutaciones cross-site se bloquean por `Origin`.
- **Parsers aislados** en subproceso con límites de CPU/RAM/descriptores, timeout y limpieza; PDF limitado a 5000 páginas.
- Rate limiter con memoria acotada (`AUTORAG_RATE_LIMIT_MAX_KEYS`), métricas y `429`/`Retry-After`.
- Logs estructurados con redacción de secretos y sin contenido documental completo.
- Auditoría local de acciones y export de diagnósticos sin secretos.

---

## Arquitectura

```mermaid
flowchart LR
    UI["React 18 · 7 vistas"] -->|REST + SSE| API["FastAPI /api/v1"]
    API --> ING["01 Ingestión<br/>parsers · OCR · assets"]
    API --> RAG["04 Reasoning<br/>BM25 · vector · RRF · GraphRAG"]
    API --> EVAL["05 Evaluación"]
    ING --> PIPE["Pipeline 9 etapas<br/>orquestador SQLite"]
    PIPE --> DB[("SQLite WAL + FTS5<br/>fuente de verdad")]
    PIPE --> VEC[("Qdrant local<br/>índice reconstruible")]
    PIPE --> GRAPH["03 Grafo<br/>NetworkX + SQLite"]
    RAG --> VEC
    RAG --> DB
    RAG --> LLM["Ollama localhost<br/>chat · embeddings · VLM"]
    EVAL --> RAG
    DB --> UI
```

**Decisiones clave**

- **SQLite es la fuente de verdad**; Qdrant y NetworkX son índices reconstruibles.
- **Un único proceso** (uvicorn, 1 worker) posee Qdrant embebido; los jobs corren como tareas asyncio.
- **Idempotencia** por SHA-256, `chunk_id` determinista y outbox reintentable.
- **Degradación honesta**: sin Ollama se usa un embedder hash determinista y respuestas extractivas citadas; el estado se muestra en la UI y en `/system/health`.
- Documentación técnica completa en [`.factory/`](.factory) y [docs/](docs).

---

## Requisitos

| Componente | Versión | Obligatorio |
| --- | --- | --- |
| Linux nativo | x86_64 | Sí |
| Python | 3.12 (gestionado con `uv`) | Sí |
| Node.js | ≥ 20.19 / 22.12 (instalación local automática) | Solo frontend |
| `uv` | ≥ 0.5 | Sí |
| Ollama | opcional, `127.0.0.1:11434` | Recomendado para IA generativa |
| RAM / disco | 8 GB / 10 GB libres (referencia: 15 GB, 8 CPU) | — |
| GPU | opcional; VRAM no siempre detectable | — |

> **Sin Docker, sin Kubernetes, sin contenedores.** El repositorio puede vivir en exFAT; el entorno Python, Node y `node_modules` se alojan en `~/.local/share/autorag-forge` (ver [ADR-013](.factory/DECISIONS.md) y `scripts/env.sh`).

---

## Inicio rápido

```bash
git clone https://github.com/murdok1982/AUTORAG-FORGE-2.0.git
cd AUTORAG-FORGE-2.0

make install          # uv sync + Node local + npm install + directorios
./scripts/start.sh    # API + frontend compilado en http://127.0.0.1:8000
```

Abre **<http://127.0.0.1:8000>**.

```bash
./scripts/status.sh   # salud de motores y contadores
./scripts/doctor.sh   # diagnóstico (--json para automatización)
./scripts/stop.sh
```

### Activar IA generativa local (opcional pero recomendado)

```bash
ollama pull bge-m3            # embeddings (1.2 GB aprox.)
ollama pull qwen2.5:14b       # chat/razonamiento
# opcionales
ollama pull qwen2.5vl:7b      # visión
```

En **Control → Modelos** pulsa *Descubrir*, selecciona los modelos y guarda. Cambiar el modelo de embeddings exige **reindexar** (la UI lo advierte; nunca se cambia en silencio). Sin Ollama, el sistema funciona en modo `hash-512-v1` + respuestas extractivas, claramente etiquetado.

---

## Uso en 5 minutos

1. **Importa** un PDF, EPUB, DOCX, TXT o Markdown desde *Ingesta*. Puedes arrastrar varios o dejar archivos en `inbox/` y pulsar *Escanear inbox*.
2. Observa las **9 etapas** en tiempo real: validación → parsing/OCR → chunking → indexación → cross-linking → grafo → resúmenes → análisis cruzado → índice maestro.
3. Abre la **Biblioteca** y entra en la ficha: resumen ejecutivo, capítulos, visor por página, entidades, conexiones y glosario.
4. Pregunta en **Knowledge Chat** con modo `HYBRID`, `GRAPH_SYNTHESIS`, `CONTRADICTIONS` o `SCOPED`. Cada respuesta incluye motor, cobertura, limitaciones y citas.
5. Pulsa una **cita** para abrir el fragmento exacto en el visor.
6. Explora el **Grafo** y el **Índice maestro** para descubrir puentes, comunidades y contradicciones.
7. Ejecuta un **benchmark** en *Evaluación* y compara dos ejecuciones.
8. Crea un **backup** desde *Control → Mantenimiento* y pruébalo restaurándolo en un directorio aislado.

Guía detallada: [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

---

## API (resumen)

Base: `http://127.0.0.1:8000/api/v1`. OpenAPI: `/api/v1/openapi.json` · índice HTML: `/api/v1/docs`.

```bash
# Sesión administrativa (recomendada para la UI; las mutaciones exigen CSRF)
curl -c cookies.txt -X POST http://127.0.0.1:8000/api/v1/session/login \
  -H 'Content-Type: application/json' -d '{"token":"'"$AUTORAG_API_TOKEN"'"}'
CSRF=$(awk '$6=="autorag_csrf" {print $7}' cookies.txt)

# Importar (si hay token configurado, añade -H "X-API-Token: ..." o la cookie + CSRF)
curl -b cookies.txt -H "X-CSRF-Token: $CSRF" \
  -F "file=@manual.pdf" http://127.0.0.1:8000/api/v1/ingestion/upload

# Consultar
curl -s -X POST http://127.0.0.1:8000/api/v1/chat/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"¿Qué dice el corpus sobre recuperación híbrida?","mode":"HYBRID"}' | jq

# Streaming SSE
curl -N -X POST http://127.0.0.1:8000/api/v1/chat/stream \
  -H 'Content-Type: application/json' \
  -d '{"question":"¿Qué documentos se contradicen?","mode":"CONTRADICTIONS"}'
```

Contrato SSE: eventos `retrieval`, `tokens`, `citations`, `done`, `error`. Ejemplo de respuesta:

```json
{
  "answer": "…",
  "answer_engine": "ollama | extractive_fallback | guard-no-evidence",
  "citations": [
    {
      "citation_id": "CIT-001",
      "doc_id": "doc_…",
      "chunk_id": "chk_…",
      "page_start": 25,
      "page_end": 26,
      "excerpt": "Fragmento literal verificado",
      "valid": true
    }
  ],
  "retrieval": { "bm25": [], "vector": [], "fused": [], "coverage": 0.72 },
  "limitations": ["…"]
}
```

API completa (todos los routers, paginación, errores, códigos): [docs/API.md](docs/API.md) y [`.factory/API_CONTRACTS.md`](.factory/API_CONTRACTS.md).

---

## Estructura del repositorio

```text
AUTORAG-FORGE-2.0/
├── AGENTS.md                  # contratos operativos de los agentes
├── Makefile                   # install / dev / test / lint / build / verify
├── .factory/                  # SDD: SPEC, ARCHITECTURE, DATA_MODEL, TASKS, …
├── backend/
│   ├── app/
│   │   ├── api/               # routers REST + SSE + WebSocket
│   │   ├── core/              # contenedor, seguridad, errores, logging
│   │   ├── db/                # SQLite WAL, migraciones, repositorios
│   │   ├── vector/            # embeddings, Qdrant, outbox
│   │   ├── llm/               # cliente Ollama, prompts, rerank
│   │   ├── ingestion/         # validadores, parsers, OCR, assets
│   │   ├── pipeline/          # 9 etapas, chunking, worker, watcher
│   │   ├── graph/             # extracción, resolución, grafo, análisis
│   │   ├── rag/               # retrieval, citas, answer, modos
│   │   ├── evaluation/        # métricas y benchmarks
│   │   ├── backup/            # snapshots y restore aislado
│   │   └── resources/         # perfiles ECO/BALANCED/PERFORMANCE/MANUAL
│   ├── tests/                 # 459 pruebas: unit, integration, security, e2e, perf
│   └── pyproject.toml
├── frontend/                  # React 18 + TypeScript + Vite + Tailwind + Cytoscape
│   ├── src/features/          # dashboard, ingestion, chat, library, graph, …
│   ├── src/components/ui/     # design system y estados
│   ├── e2e/                   # Playwright
│   └── dist/                  # build servido por FastAPI
├── scripts/                   # install/start/stop/status/doctor/backup/restore/…
├── storage/                   # datos locales (excluido de Git)
└── docs/                      # guías de instalación, arquitectura, API, seguridad…
```

---

## Verificación real (este entorno)

| Comprobación | Comando | Resultado |
| --- | --- | --- |
| Backend (459 tests) | `cd backend && uv run pytest -q` | **459 passed** |
| Cobertura | `uv run pytest --cov=app` | **87 %** (8 533 statements; objetivo 90 % no alcanzado) |
| Lint backend | `uv run ruff check app tests` | 0 errores |
| Tipos backend | `uv run mypy app` | 0 errores (104 módulos) |
| Frontend tipos/lint | `bash scripts/frontend.sh typecheck && … lint` | 0 errores |
| Frontend unitarios | `bash scripts/frontend.sh test` | **31 passed** |
| Build producción | `bash scripts/frontend.sh build` | OK (dist copiado) |
| E2E Playwright | `bash scripts/frontend.sh e2e` | **1 flujo completo verde (7,2 s)** |
| Dependencias Python | `uv run pip-audit` | **0 vulnerabilidades conocidas** |
| Dependencias Node | `npm audit --audit-level=high` | **0 high / 0 critical** (4 low) |
| Rendimiento (referencia) | ver abajo | PDF 3 pág. en 0.42 s · BM25 1k p95 3.7 ms · RAG extractivo p95 15 ms |
| Escalado léxico | `uv run python tests/performance/bench_scale.py --sizes 1000 10000 50000 100000` | p95 3,7 / 23,6 / 104,6 / 208,6 ms |

> **Limitación del entorno de referencia:** no hay Ollama ni GPU instalados. Por eso los embeddings son `hash-512-v1` y las respuestas usan el motor extractivo. La arquitectura, los clientes, el versionado y el reindexado a Ollama están implementados y probados; al instalar los modelos, el sistema cambia de colección y reindexa de forma explícita.

Detalle completo, comandos ejecutados y resultados en [`.factory/FINAL_REPORT.md`](.factory/FINAL_REPORT.md).

---

## Seguridad

Modelo de amenazas, controles y evidencias: [docs/SECURITY.md](docs/SECURITY.md) y [`.factory/SECURITY_AUDIT.md`](.factory/SECURITY_AUDIT.md).

- **Prompt injection:** contexto delimitado como datos, sin herramientas, sin ejecución, sin descargas.
- **Archivos:** magic bytes, límites de tamaño/descompresión, ZIP bomb, XXE, path traversal, permisos restrictivos.
- **Web:** CSP estricta, CORS explícito, cabeceras, rate limiting acotado, Markdown saneado, sin `dangerouslySetInnerHTML`, sesión HttpOnly + CSRF, validación de `Origin` en mutaciones.
- **Red:** loopback por defecto; Ollama solo loopback validado con `ipaddress`; SSRF bloqueado; exponer fuera de loopback exige `AUTORAG_ALLOW_PUBLIC_BIND=true`.
- **Recuperación:** scope aplicado en SQL, Qdrant, fallback, vecinos y grafo, con segunda barrera en memoria.
- **Documentos:** parsers en subproceso con `RLIMIT_AS/CPU/NOFILE/FSIZE`, timeout, `killpg`, temp privado, ZIP/XXE/symlink/size checks.
- **Integridad:** SHA-256 de documentos/chunks/citas, manifiestos de backup, auditoría local, histórico de métricas sin secretos.
- **Limitaciones declaradas:** sin cifrado en reposo; no apto para exponer en red sin proxy autenticado; el sandbox no tiene namespace de red; BM25 escala lineal (ver más abajo).

Si encuentras una vulnerabilidad, abre un issue privado o contacta al mantenedor. No publiques exploits con documentos reales.

---

## Operación

```bash
./scripts/start.sh                 # arranque (1 proceso, Qdrant propietario único)
./scripts/status.sh                # salud y contadores
./scripts/doctor.sh --json         # diagnóstico automatizable
./scripts/backup.sh                # snapshot consistente + manifiesto
./scripts/restore.sh <backup_id>   # restauración aislada
./scripts/update.sh                # git pull + deps + build + verificación
./scripts/uninstall.sh             # conserva datos salvo --purge-data --yes
```

- **Backups:** SQLite Backup API + documentos + assets + snapshot lógico de Qdrant + manifiesto SHA-256; verificación y restore en `storage/backups/restore/`.
- **Mantenimiento:** reconciliar índices, reindexar, reconstruir grafo, vacuum, diagnósticos ZIP (secretos redactados).
- **Logs:** `storage/logs/app.log` (JSON, rotación, redacción).
- **Datos:** `storage/app.db`, `storage/library/<sha>`, `storage/assets/<sha>/`, `storage/qdrant_db/`.

Ver [docs/OPERATIONS.md](docs/OPERATIONS.md).

---

## Desarrollo

```bash
make dev            # API con recarga en 127.0.0.1:8000
make frontend-dev   # Vite en 127.0.0.1:5173 con proxy /api
make test           # pytest
make lint           # ruff + mypy + eslint
make verify         # lint + tests + build + vitest
make e2e            # Playwright contra backend real
make audit          # pip-audit + npm audit
```

- Convenciones: [AGENTS.md](AGENTS.md).
- Backlog y estado: [`.factory/TASKS.md`](.factory/TASKS.md).
- Decisiones: [`.factory/DECISIONS.md`](.factory/DECISIONS.md).
- Estrategia de pruebas: [`.factory/TEST_STRATEGY.md`](.factory/TEST_STRATEGY.md).

> **Nota exFAT:** este repositorio se ejecutó en un volumen exFAT (sin symlinks ni permisos POSIX). `scripts/env.sh` coloca el venv, Node y `node_modules` en `~/.local/share/autorag-forge`; `scripts/frontend.sh` sincroniza el código y devuelve `frontend/dist`. Es una decisión documentada, no un workaround oculto.

---

## Limitaciones conocidas

- **Ollama ausente en el entorno de referencia:** modo hash/extractivo, declarado en la UI y en `health`. No se simulan respuestas de un LLM.
- **VRAM no detectable** sin `nvidia-smi`; el sistema lo declara y usa perfiles CPU.
- **Sin cifrado en reposo**: el perímetro es el usuario del SO y los permisos del volumen. Un volumen exFAT no aplica permisos POSIX; se recomienda ext4 para bibliotecas sensibles.
- **Docling no instalado**: PyMuPDF es el parser PDF primario (ADR-003); Docling puede activarse si se instala, a costa de >2 GB y mayor latencia.
- **Restauración de Qdrant**: el backup conserva un snapshot lógico JSONL; los vectores pueden reconstruirse con *Reindexar corpus*. Los documentos, chunks, grafo y metadatos se restauran completos.
- **Un solo proceso**: Qdrant embebido no admite escritores multiproceso. Para bibliotecas muy grandes, usar Qdrant server local (el adaptador está aislado en `app/vector/store.py`).
- **Escalado léxico:** FTS5+BM25 es lineal con las coincidencias; medido 208,6 ms p95 a 100k chunks. Para >250k se requiere sharding/motor léxico dedicado (T-072); no se declara soporte de 1M chunks.
- **Sandbox sin namespace de red:** los parsers no reciben URLs ni credenciales, pero no hay aislamiento de red por namespace (T-073).
- **Cobertura 86%:** por debajo del objetivo 90% de V3; los módulos nuevos están entre 81% y 99%. No se rebajaron pruebas.
- **No multiusuario**: pensado para un operador local; no exponer en `0.0.0.0` sin autenticación de proxy.

---

## Documentación

| Documento | Contenido |
| --- | --- |
| [docs/INSTALLATION.md](docs/INSTALLATION.md) | Instalación reproducible, Node/uv/Ollama, exFAT, verificación |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Componentes, flujos, datos, concurrencia, versionado |
| [docs/API.md](docs/API.md) | Endpoints, payloads, SSE, errores, ejemplos |
| [docs/SECURITY.md](docs/SECURITY.md) | Amenazas, controles, pruebas adversariales, límites |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Flujos por vista y buenas prácticas |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | Arranque, backup/restore, mantenimiento, actualización |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Diagnóstico por síntoma |
| [.factory/FINAL_REPORT.md](.factory/FINAL_REPORT.md) | Informe final con comandos y resultados reales |

---

## Licencia

MIT. Consulta [LICENSE](LICENSE).

**AutoRAG-Forge 2.0** — soberanía documental, trazabilidad y evidencia. Sin atajos, sin datos fuera de tu máquina.
