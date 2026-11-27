# VISION — AUTORAG-FORGE 2.0

## 1. Problema
Las bibliotecas documentales personales e institucionales contienen conocimiento que las herramientas convencionales no pueden relacionar. La búsqueda por palabras clave encuentra páginas, no conocimiento; los asistentes en la nube exigen entregar documentos privados a terceros.

## 2. Visión
Una plataforma local que transforme una biblioteca en un **corpus inteligente**: cada documento se comprende, se fragmenta con procedencia exacta, se indexa de forma híbrida (léxica + vectorial), se conecta con el resto de la biblioteca mediante un grafo de entidades, relaciones y afirmaciones, y se puede interrogar con respuestas fundamentadas y citas verificables.

## 3. Principios
1. **Soberanía:** todo el cómputo y los datos permanecen en la máquina. Sin Docker, sin cloud, sin telemetría.
2. **Verificabilidad:** ninguna respuesta sin evidencia; ninguna cita sin fragmento real; ninguna tarea marcada sin prueba ejecutada.
3. **Resiliencia:** la cola sobrevive reinicios; cada etapa es idempotente y reanudable.
4. **Honestidad:** si un modelo, GPU u OCR no está disponible, el sistema lo declara y degrada con una alternativa real, nunca simula.
5. **Trazabilidad:** toda entidad, relación y afirmación conserva documento, chunk, página, evidencia y modelo extractor.

## 4. Usuario objetivo
Investigadores, estudiantes, periodistas, equipos legales y cualquier persona con una biblioteca privada que necesite contrastar fuentes, detectar coincidencias y contradicciones y generar dossiers trazables.

## 5. Resultado esperado
Una aplicación operativa con siete vistas (Dashboard, Ingesta, Chat, Biblioteca, Grafo, Índice Maestro, Control del Sistema), seis motores verificables, API versionada, backup/restore probado y documentación de operación.

## 6. No objetivos
- Multiusuario en red / SaaS.
- Entrenamiento de modelos.
- Dependencia de servicios externos de IA.
- Edición colaborativa en tiempo real.
