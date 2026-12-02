# Notas de versión — AutoRAG-Forge 3.0.0

Fecha: 2026-12-02 · Base: 2.0.0 · Compatibilidad de datos: aditiva.

## Novedades verificadas

### Evidencia y razonamiento
- Citas: todo marcador `CIT-*` que no resuelve a una cita validada se
  neutraliza como `[cita no verificada]`; nunca se sustituye por otra cita.
- Claims atómicos con tipo (`FACT`, `INFERENCE`, `HYPOTHESIS`,
  `CONTRADICTION`, `TEMPORAL_CLAIM`, `UNKNOWN`) y estado de verificación
  (`INSUFFICIENT_EVIDENCE` … `LEVEL3_SUPPORTED`).
- El nivel 3 se declara `lexical_overlap`; no se presenta como NLI ni como
  probabilidad de verdad.
- Consulta normal y SSE comparten el mismo post-proceso (`_finalize`).

### Recuperación
- Query Planner determinista con intención, complejidad, etapas activas y
  motivos. Los pesos de fusión no se alteran sin evidencia medida.
- Chunking adaptativo por formato, densidad y presupuesto de contexto; la
  versión queda registrada en cada chunk.

### Ingesta
- Nuevos parsers: HTML, CSV, JSON, XML, XLSX y PPTX, con detección por
  contenido, límites de estructura y rechazo de XML con entidades.
- El watcher vigila todos los formatos soportados desde una única fuente.

### Grafo
- Intervalos `valid_from`/`valid_to` en relaciones y afirmaciones.
- Consultas `as_of` en grafo, subgrafo y relaciones; historial por entidad.

### Plataforma
- Registro de artefactos con checksum inmutable, activación y rollback;
  `requires_reindex` al cambiar dimensión de embeddings.
- Memoria con procedencia obligatoria, TTL y auditoría; nunca se inyecta en el
  prompt ni se presenta como evidencia.
- Supervisor multiagente determinista: seis agentes, presupuesto de pasos,
  bloqueo de entrega ante fallo de scope.
- SDK Python tipado solo loopback y SBOM CycloneDX 1.5 local.
- Progreso del backlog calculado desde `TASKS.md`.

## Migraciones
`005_artifact_registry`, `006_knowledge_memory`, `007_eval_claims`,
`008_temporal_graph`. Todas aditivas; los backups 2.0 se migran al abrir.

## Limitaciones declaradas
- Cobertura global 85 % (< 90 %).
- NLI real y cross-encoder no implementados.
- Contradicciones temporales semánticas y routing de modelos por rol pendientes.
- Sin cifrado en reposo; KaTeX mantiene advisory LOW.
- Escala >250k chunks no medida en este entorno.
