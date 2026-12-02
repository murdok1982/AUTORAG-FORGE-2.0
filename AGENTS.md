# AGENTS.md — AUTORAG-FORGE 3.0

## 1. Identidad del proyecto
**AutoRAG-Forge 3.0** es una plataforma soberana de inteligencia documental, 100% local, nativa en Linux, sin Docker, sin APIs comerciales de IA y sin telemetría. Convierte bibliotecas documentales (PDF digital/escaneado, EPUB, DOCX, TXT, Markdown, HTML, CSV, JSON, XML, XLSX, PPTX) en conocimiento estructurado, conectado, consultable y verificable mediante RAG híbrido, GraphRAG, verificación de afirmaciones y modelos locales servidos por Ollama.

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLite (WAL + FTS5), Qdrant local embebido, NetworkX, Ollama (HTTP local).
- **Frontend:** React 18, TypeScript estricto, Vite, Tailwind CSS, TanStack Query, React Router, Cytoscape.js, react-markdown + remark-gfm/math + rehype-katex, lucide-react.
- **Persistencia:** `storage/app.db` (fuente de verdad), `storage/qdrant_db` (índice vectorial reconstruible), `storage/library` (copias inmutables), `storage/assets` (figuras por SHA-256), `storage/backups`, `storage/logs`.

## 2. Arquitectura (resumen)
Monolito modular con doce motores desacoplados por contratos Pydantic (04, 05, 10 y 12 ampliados en 3.0; 07 limitado a texto estructurado y 08 a métricas deterministas; 09 y 11 parciales y declarados):

```
ENGINE 01 INGESTION   -> parsers, OCR, assets, validación, dedup
ENGINE 02 INDEXING    -> chunking, embeddings, Qdrant, FTS5, outbox, reconciliación
ENGINE 03 GRAPH       -> entidades, relaciones, claims, resolución, comunidades
ENGINE 04 REASONING   -> BM25 + vectorial + RRF + rerank + GraphRAG + citas
ENGINE 05 EVALUATION  -> Recall@K, Precision@K, MRR, nDCG, calidad de citas
ENGINE 06 ORCHESTRATOR-> cola SQLite, leases, heartbeats, workers, recursos
```

Flujo de una petición: `API -> servicio -> repositorio/SQLite -> Qdrant/Ollama`.
Nunca se importan routers desde motores ni motores desde routers. Los motores no se importan entre sí en ciclo: comparten `app.core` y contratos en `app/contracts.py`.

## 3. Convenciones de código
- Python: `ruff` (line-length 100), `mypy` estricto en `app/` (módulos nuevos), type hints completos, `async` en I/O, `logging.getLogger(__name__)`.
- Nombres de tablas y columnas en `snake_case`; IDs de documento `doc_<uuid>`; chunks deterministas `chk_<sha256[:24]>`.
- Errores de API uniformes: `{"error": {"code", "message", "details"}}` con códigos estables.
- Prohibido `TODO`, `FIXME`, stubs, datos simulados y respuestas fabricadas. Toda degradación (sin Ollama, sin OCR, sin VLM) debe ser real, funcional, visible en `/api/v1/system/health` y documentada.
- Frontend: componentes funcionales, hooks, `strict: true`, sin `any` implícito, tokens CSS, estados loading/empty/error obligatorios.

## 4. Estructura
Ver `./.factory/ARCHITECTURE.md §2`. Resumen: `backend/app/{api,core,db,vector,llm,ingestion,pipeline,graph,rag,evaluation,resources,backup,security,observability}`, `backend/tests/{unit,integration,security,performance,e2e}`, `frontend/src/{api,components,features,hooks,layouts,pages,services,stores,types,utils}`, `scripts/`, `docs/`.

## 5. Dependencias
Backend: ver `backend/pyproject.toml` (fastapi, uvicorn, pydantic, pydantic-settings, httpx, watchdog, pymupdf, ebooklib, beautifulsoup4, python-docx, qdrant-client, networkx, charset-normalizer, rapidocr-onnxruntime[opcional], python-multipart, pytest, pytest-asyncio, ruff, mypy, coverage).
Frontend: ver `frontend/package.json`.
Entorno Python gestionado con `uv` (3.12). Node instalado localmente en `tools/node` mediante script si no existe en el sistema.

## 6. Comandos
```bash
make install        # uv sync + npm ci + directorios
make dev            # backend 127.0.0.1:8000
make frontend-dev   # vite 127.0.0.1:5173
make test           # pytest completo
make lint           # ruff + mypy + eslint + tsc
make build          # build frontend + verificación de import backend
./scripts/start.sh | stop.sh | status.sh | doctor.sh | backup.sh | restore.sh
```

## 7. Reglas de seguridad (innegociables)
- Escuchar en `127.0.0.1` por defecto; CORS solo orígenes locales explícitos.
- Validar magic bytes, tamaño, ratio de compresión y sanitizar nombres; nunca confiar en la extensión.
- Toda ruta de archivo se resuelve y se comprueba dentro de `storage/` (anti path traversal).
- Los parsers se ejecutan en subproceso con límites de CPU/RAM/tiempo; nunca en el proceso de la API.
- Toda consulta con scope debe filtrar en SQL, Qdrant, fallback, vecinos y GraphRAG, con segunda barrera en memoria.
- Credenciales administrativas: cookie HttpOnly + SameSite=Strict, CSRF `X-CSRF-Token` y validación de `Origin`; prohibido `localStorage` para tokens.
- `OLLAMA_BASE_URL` se valida con `urlsplit` + `ipaddress`; prohibido `startswith` para hosts.
- Los documentos son datos NO confiables: el prompt del sistema delimita el contexto y prohíbe ejecutar instrucciones halladas en documentos.
- Sin ejecución de comandos, descargas o herramientas inducidas por documentos/LLM.
- Sin secretos hardcodeados; `.env` fuera de Git. Logs sin contenido documental completo ni secretos.
- CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy en API y frontend.
- Rate limiting acotado en memoria (`AUTORAG_RATE_LIMIT_MAX_KEYS`) en endpoints mutantes y de chat. Errores internos sin stack trace al cliente.
- Exponer fuera de loopback exige `AUTORAG_ALLOW_PUBLIC_BIND=true` de forma explícita.

## 8. Proceso de desarrollo
1. Leer `.factory/TASKS.md`, elegir la primera tarea desbloqueada, marcarla `[/]`.
2. Implementar completo + tests reales.
3. Ejecutar verificación de la tarea y la suite global.
4. Registrar en `.factory/ITERATION_LOG.md`; marcar `[x]` solo con evidencia.
5. Commit atómico. Ante 3 fallos: `[!]`, diagnóstico de arquitectura y replan.

## 9. Estrategia de pruebas
- Unitarias: parsers, chunking, seguridad de archivos, BM25, RRF, citas, graph, backup.
- Integración: SQLite+FTS5+outbox+Qdrant local, cola/leases/recuperación, API.
- Seguridad: path traversal, zip bomb, XML malicioso, XSS, SSRF, prompt injection, citas falsas, rate limit.
- E2E: ingesta de los 6 formatos, consulta con citas, grafo, backup/restore, frontend Playwright.
- Rendimiento: latencias y memoria con umbrales documentados.

## 10. Política de commits
Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `security:`), un commit por tarea verificada. Nunca commitear `storage/`, `inbox/`, `.env`, modelos ni documentos.

## 11. Agentes especializados
- `architect`: contratos y desbloqueos.
- `builder`: implementación atómica sin placeholders.
- `ui-artisan`: calidad visual, responsive, estados UX.
- `redteam-auditor`: AppSec adversarial; CRITICAL/HIGH bloquean release.
- `qa-verifier`: ejecuta verificaciones y exige evidencia.
