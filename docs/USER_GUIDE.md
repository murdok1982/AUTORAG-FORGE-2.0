# Guía de usuario — AutoRAG-Forge 2.0

## 0. Antes de empezar

- La aplicación es local: `http://127.0.0.1:8000`.
- Todo ocurre en tu máquina; no hay telemetría ni servicios externos.
- El estado del sistema (motores, embeddings, worker) aparece en la barra lateral y en **Control**.
- Si Ollama no está disponible verás el badge `degraded`: el sistema usa embeddings hash y respuestas extractivas citadas. Es funcional y honesto, no una simulación.

## 1. Dashboard

**Para qué sirve:** visión operativa del corpus y de los motores.

- Tarjetas: documentos, chunks, entidades, comunidades, consultas, jobs, embeddings, recursos.
- **Actividad reciente:** auditoría local (importaciones, borrados, reindexados, backups).
- **Estado de motores:** SQLite/FTS5, Qdrant, Ollama, worker.
- **Recursos:** RAM, disco, CPU, perfil activo, VRAM (si es detectable).
- **Pipeline:** contadores por etapa y outbox vectorial.
- **Documentos recientes:** acceso directo a la ficha.

Si la biblioteca está vacía verás un estado vacío con CTA a Ingesta.

## 2. Centro de ingesta

### Importar

1. Arrastra archivos al panel o haz clic para seleccionar.
2. Formatos: PDF, EPUB, DOCX, TXT, MD/Markdown. Máximo 200 MB por archivo (configurable).
3. Cada archivo se valida por magic bytes, se calcula su SHA-256 y se comprueba si ya existe.
4. Si es duplicado, se te indica y se reutiliza el documento existente.
5. El job aparece en la tabla y avanza por 9 etapas.

### Inbox

- Copia archivos a `inbox/` y pulsa **Escanear inbox**.
- El watcher también los detecta automáticamente (con debounce).
- Los archivos invisibles (`.`) y extensiones no soportadas se ignoran.

### Seguir el progreso

- La tabla muestra estado, intento, progreso (etapas completadas) y tiempo.
- Flecha para expandir las etapas: estado, duración, versión y error.
- **Cancelar:** cooperativo; se aplica en el siguiente checkpoint.
- **Reintentar:** reencola un job fallido o en DLQ.
- **Reprocesar:** crea un job nuevo que recorre el pipeline completo (útil tras cambiar parser/modelo).

### Problemas típicos

- `ERROR`: expande etapas y revisa el mensaje. Si es OCR, comprueba `Control → Motores → OCR`.
- `dead`: superó `JOB_RETRY_LIMIT`; revisa `/maintenance/dlq` y reintenta tras corregir la causa.
- Si el documento queda `QUEUED` mucho tiempo, revisa worker y backpressure en Control.

## 3. Biblioteca

### Listado

- Búsqueda por título/autor/resumen, filtros por estado/formato, orden y paginación.
- Tarjetas con formato, estado, autor, páginas, resumen y número de chunks.

### Ficha documental

**Resumen**
- Resumen ejecutivo (modelo o extractor declarado).
- Resúmenes por capítulo.
- Metadatos: parser, chunking, embeddings, SHA-256, fechas.

**Visor**
- PDF: iframe del original con salto a página (`#page=N`).
- TXT/MD/EPUB/DOCX: texto extraído por página con navegación anterior/siguiente.
- Si llegas desde una **cita**, se muestra el fragmento citado y un enlace a su página.
- Figuras extraídas por SHA-256.

**Entidades**
- Nombre, tipo, menciones y descripción; enlace al grafo.

**Conexiones**
- Insights entre documentos: coincidencia, refuerzo, ampliación, matización, contradicción, información insuficiente.
- Evidencia A/B con documento y texto.

**Glosario**
- Términos derivados de entidades con definición extraída.

**Acciones**
- **Dossier:** descarga Markdown con resumen, capítulos, entidades, glosario y análisis.
- **Reprocesar:** reejecuta el pipeline.
- **Eliminar:** borrado en cascada (requiere confirmación; auditado).

## 4. Knowledge Chat

### Enviar una pregunta

1. Elige modo:
   - **Híbrido (HYBRID):** BM25 + vectorial + RRF.
   - **GraphRAG (GRAPH_SYNTHESIS):** añade expansión de entidades y relaciones (1–2 saltos).
   - **Contradicciones (CONTRADICTIONS):** busca posturas enfrentadas y matizaciones.
   - **Con scope (SCOPED):** limita a los documentos seleccionados.
2. Opcional: abre **Scope**, filtra y marca documentos.
3. Escribe y pulsa **Enviar** (Enter). Shift+Enter añade línea.
4. La respuesta se transmite en streaming; puedes **Detener**.

### Leer la respuesta

- Badge de motor: `Ollama local` o `Extractivo`.
- Cobertura léxica (no es probabilidad de verdad).
- Latencia y número de citas verificadas.
- **Limitaciones y avisos:** por qué se usó el modo extractivo, cobertura, etc.
- **Fuentes:** cada cita muestra documento, página, excerpt y botón **Abrir en el visor**.
- Si el modelo cita un identificador inexistente, se marca «cita no verificada» y se reporta.

### Historial

- Panel izquierdo con conversaciones; clic para cargar; papelera para eliminar.
- **Nueva** inicia una conversación limpia.

### Buenas prácticas

- Formula preguntas concretas y verificables.
- Usa `CONTRADICTIONS` cuando sospeches desacuerdo entre fuentes.
- Usa `SCOPED` para aislar un libro o autor.
- Abre siempre las citas antes de tomar decisiones críticas.

## 5. Grafo de conocimiento

- **Zoom/pan:** rueda y arrastre.
- **Buscar:** filtra por nombre de entidad.
- **Filtros:** tipo de entidad, tipo de relación, comunidad.
- **Clic en nodo:** inspector con tipo, menciones, aliases, relaciones con evidencia, documentos y comunidades.
- **Vecindario 1/2:** muestra el subgrafo alrededor del nodo seleccionado.
- **Camino más corto:** elige destino y revisa la cadena con relaciones y evidencia.
- **Grafo completo:** vuelve a la vista global.
- **Comunidades:** tarjetas con tamaño, miembros y acceso al filtro.

Los nodos y aristas son datos persistentes reales (SQLite), no decoración.

## 6. Índice maestro

Pestañas:

- **Temas:** tarjetas con documentos, subtemas y exploración (modal con documentos y entidades).
- **Puentes:** entidades que conectan varios documentos, con enlace al grafo.
- **Contradicciones:** afirmaciones enfrentadas con evidencia y confianza.
- **Autores:** distribución del corpus.

El índice se actualiza al completar `MASTER_INDEX` y puede reconstruirse desde Control.

## 7. Evaluación

1. Selecciona un documento `READY`.
2. Ajusta número de consultas y `top_k`.
3. **Generar dataset:** crea consultas sintéticas desde chunks reales.
4. Nombre del benchmark y opción de generar respuestas/validar citas.
5. **Ejecutar benchmark**.
6. Selecciona una ejecución para ver métricas y tabla por consulta.
7. Usa **Comparar** para ver el delta con otra ejecución.

Las métricas se calculan por fórmula; no hay una “puntuación mágica”. La cobertura no es probabilidad de verdad.

## 8. Control del sistema

### Estado y recursos

- Salud de motores, uptime, embeddings activos, documentos, outbox/DLQ.
- RAM/disco, CPU, load, perfil, GPU/VRAM (o su ausencia declarada).

### Modelos y configuración

- **Descubrir** refresca modelos instalados en Ollama.
- Selecciona chat, embeddings, VLM y reranker; perfil de recursos; top-K; OCR; VLM.
- **Guardar configuración** valida en servidor: un modelo no instalado devuelve 422 y nunca se aplica en silencio.
- **Recargar embeddings** cambia el embedder; si cambia la versión, requiere reindexar.

### Mantenimiento

- **Reconciliar índices:** outbox, FTS y conteos.
- **Reindexar corpus:** reembebe chunks (explícito).
- **Reconstruir grafo:** comunidades + índice maestro.
- **Crear backup:** snapshot consistente + verificación.
- **Compactar SQLite:** checkpoint + VACUUM.
- **Diagnóstico:** ZIP con health, config redactada, integridad y logs.

### Backups

- Lista con fecha, tamaño, documentos y verificación.
- **Restaurar** abre un modal; el destino debe ser un nombre simple y se crea en `storage/backups/restore/`.
- La restauración no modifica la instalación activa; al final se muestra un informe.

### Logs

- Últimas líneas redactadas; útil para diagnosticar jobs y errores.

### Token administrativo

- Si configuras `AUTORAG_API_TOKEN` en `.env`, guárdalo aquí para acciones admin.
- Se almacena solo en tu navegador; nunca se envía a terceros.

## 9. Atajos y accesibilidad

- Navegación completa por teclado; `focus-visible` visible.
- Enter envía en el chat; Shift+Enter crea línea.
- Modales cierran con Escape.
- Layout responsive: sidebar colapsable en móvil, paneles apilados.
- Contraste alto y tipografía legible; estados vacíos con CTA y errores con reintento.

---

## Novedades 3.0 en la interfaz

### Evidencia por afirmación (Chat)
Cada respuesta muestra el panel **Evidencia** con:
- estado: Respaldada, Parcial, Solo integridad, Solo fuente o Sin evidencia;
- tipo: FACT, INFERENCE, HYPOTHESIS, CONTRADICTION, TEMPORAL_CLAIM, UNKNOWN;
- cobertura (respaldadas/total) y nota de que el respaldo es léxico.

Una afirmación sin evidencia **no** se presenta como hecho. El botón de fuentes
sigue abriendo el visor en la página y chunk exactos.

### Plan de recuperación
El bloque **Recuperación** muestra intención, complejidad y etapas activas
(BM25, vector, rerank, vecinos, grafo) calculadas por el planner para esa
consulta concreta.

### Monitor de agentes
El panel **Agentes** muestra cada control (analista, recuperación, seguridad,
citas, afirmaciones y calidad), su estado y la decisión final del supervisor.
Si el auditor de seguridad detecta evidencia fuera del scope, la entrega se
bloquea.

### Grafo temporal
En **Knowledge Graph** puedes fijar una **fecha de corte**. El grafo y el
inspector muestran solo relaciones vigentes en esa fecha. El inspector incluye
el historial de relaciones y afirmaciones con su intervalo de validez.
