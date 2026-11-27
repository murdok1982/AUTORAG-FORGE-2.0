"""Generación de respuestas con Ollama o síntesis extractiva verificable."""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from typing import Any

from app.core.container import ServiceContainer
from app.rag.citations import build_citations
from app.rag.schemas import SYSTEM_PROMPT, build_context

logger = logging.getLogger(__name__)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
WORD = re.compile(r"[\wáéíóúñüÁÉÍÓÚÑÜ]{3,}", re.UNICODE)
MODE_INSTRUCTIONS = {
    "HYBRID": "Responde de forma directa y fundamentada.",
    "SCOPED": "Responde solo con la evidencia del alcance seleccionado por el usuario.",
    "GRAPH_SYNTHESIS": (
        "Sintetiza conectando entidades y relaciones del grafo. Distingue lo que afirma "
        "cada documento de las inferencias que hagas."
    ),
    "CONTRADICTIONS": (
        "Contrasta posturas: presenta la evidencia de cada documento por separado, indica "
        "si hay coincidencia, matización o contradicción, y evita declarar contradicción "
        "cuando solo hay diferencia temática."
    ),
}


class AnswerEngine:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container

    def _messages(
        self,
        question: str,
        chunks: list[dict[str, Any]],
        mode: str,
        insights: list[dict[str, Any]] | None = None,
        graph_evidence: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        context = build_context(chunks)
        extra = ""
        if graph_evidence:
            lines = [
                f"- {item['source']} --[{item['type']}]--> {item['target']}"
                for item in graph_evidence[:15]
            ]
            extra += "\n\n<GRAFO>\n" + "\n".join(lines) + "\n</GRAFO>"
        if insights:
            insight_lines = []
            for insight in insights[:8]:
                insight_lines.append(
                    f"- [{insight['classification']}] Documento A: {insight['claim_a'][:300]} "
                    f"| Documento B: {insight['claim_b'][:300]} | {insight['explanation'][:200]}"
                )
            extra += "\n\n<ANALISIS_CRUZADO>\n" + "\n".join(insight_lines) + "\n</ANALISIS_CRUZADO>"
        instruction = MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS["HYBRID"])
        user = (
            f"PREGUNTA: {question}\n"
            f"{instruction}\n"
            "Usa exclusivamente el CONTEXTO y el ANALISIS_CRUZADO. Cada afirmación debe llevar "
            "el identificador de la fuente entre corchetes, por ejemplo [CIT-001]. Si la "
            "evidencia no alcanza, dilo explícitamente y no inventes.\n"
            f"<CONTEXTO>\n{context}\n</CONTEXTO>{extra}"
        )
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ]

    async def generate(
        self,
        question: str,
        chunks: list[dict[str, Any]],
        *,
        mode: str = "HYBRID",
        insights: list[dict[str, Any]] | None = None,
        graph_evidence: list[dict[str, Any]] | None = None,
        coverage: float = 0.0,
    ) -> dict[str, Any]:
        if not chunks:
            return {
                "answer": (
                    "No hay información suficiente en la biblioteca para responder a esta "
                    "pregunta. No se ha generado ninguna afirmación sin evidencia."
                ),
                "engine": "guard-no-evidence",
                "model": None,
                "limitations": [
                    "No se recuperaron fragmentos documentales relevantes.",
                    "La ausencia de resultados no demuestra que el tema no exista en la "
                    "biblioteca; puede requerir otra formulación o más documentos.",
                ],
            }
        health = await self.container.llm.health(fast=True)
        if health.available:
            messages = self._messages(question, chunks, mode, insights, graph_evidence)
            try:
                async with self.container.llm_semaphore:
                    result = await self.container.llm.chat(messages, temperature=0.2)
                limitations = [
                    "Respuesta generada por un modelo local; verifica las citas antes de "
                    "usarla en decisiones críticas.",
                    f"Cobertura léxica de la pregunta en el contexto: {coverage:.0%}. "
                    "No es una probabilidad matemática de veracidad.",
                ]
                if graph_evidence:
                    limitations.append(
                        "La expansión GraphRAG se limita a dos saltos para evitar ruido."
                    )
                return {
                    "answer": result.content.strip(),
                    "engine": "ollama",
                    "model": result.model,
                    "limitations": limitations,
                }
            except Exception as exc:
                logger.info("Generación LLM falló: %s", type(exc).__name__)
        answer = extractive_answer(question, chunks, mode=mode, insights=insights)
        limitations = [
            "Modo extractivo: no hay modelo generativo local disponible; la respuesta son "
            "fragmentos literales seleccionados y citados.",
            f"Cobertura léxica de la pregunta en el contexto: {coverage:.0%}. "
            "No es una probabilidad de veracidad.",
        ]
        return {
            "answer": answer,
            "engine": "extractive_fallback",
            "model": "extractive-v1",
            "limitations": limitations,
        }

    async def stream(
        self,
        question: str,
        chunks: list[dict[str, Any]],
        *,
        mode: str = "HYBRID",
        insights: list[dict[str, Any]] | None = None,
        graph_evidence: list[dict[str, Any]] | None = None,
        coverage: float = 0.0,
    ) -> AsyncIterator[dict[str, Any]]:
        if not chunks:
            answer = (
                "No hay información suficiente en la biblioteca para responder a esta "
                "pregunta. No se ha generado ninguna afirmación sin evidencia."
            )
            for token in _chunks(answer):
                yield {"event": "tokens", "data": {"text": token}}
            yield {
                "event": "done",
                "data": {
                    "answer": answer,
                    "engine": "guard-no-evidence",
                    "model": None,
                    "limitations": ["No se recuperaron fragmentos relevantes."],
                },
            }
            return
        health = await self.container.llm.health(fast=True)
        generated = ""
        engine = "extractive_fallback"
        model = "extractive-v1"
        error: str | None = None
        if health.available:
            messages = self._messages(question, chunks, mode, insights, graph_evidence)
            try:
                async with self.container.llm_semaphore:
                    async for token in self.container.llm.chat_stream(messages):
                        generated += token
                        yield {"event": "tokens", "data": {"text": token}}
                engine = "ollama"
                model = health.models[0].name if health.models else "ollama"
            except Exception as exc:
                error = type(exc).__name__
                logger.info("Streaming LLM falló: %s", error)
        if not generated:
            generated = extractive_answer(question, chunks, mode=mode, insights=insights)
            for token in _chunks(generated):
                yield {"event": "tokens", "data": {"text": token}}
        limitations = [
            f"Cobertura léxica de la pregunta en el contexto: {coverage:.0%}. "
            "No es una probabilidad matemática de veracidad."
        ]
        if engine == "extractive_fallback":
            limitations.insert(
                0,
                "Modo extractivo: fragmentos literales seleccionados y citados; no hay "
                "modelo generativo local disponible."
                + (f" (fallo de streaming: {error})" if error else ""),
            )
        else:
            limitations.insert(
                0,
                "Respuesta generada por un modelo local; verifica las citas antes de usarla.",
            )
        yield {
            "event": "done",
            "data": {
                "answer": generated,
                "engine": engine,
                "model": model,
                "limitations": limitations,
            },
        }


def _chunks(text: str, size: int = 28) -> list[str]:
    return [text[index : index + size] for index in range(0, len(text), size)]


def extractive_answer(
    question: str,
    chunks: list[dict[str, Any]],
    *,
    mode: str = "HYBRID",
    insights: list[dict[str, Any]] | None = None,
) -> str:
    terms = {word.lower() for word in WORD.findall(question)}
    lines: list[str] = []
    citations = build_citations(chunks, query=question, limit=6)
    citation_by_chunk = {citation.chunk_id: citation for citation in citations}
    seen: set[str] = set()
    text_chunks = [chunk for chunk in chunks if chunk.get("chunk_type", "text") == "text"]
    candidates = text_chunks or chunks
    for chunk in candidates[:6]:
        citation = citation_by_chunk.get(str(chunk["id"]))
        if citation is None:
            continue
        content = " ".join(str(chunk.get("content", "")).split())
        section = str(chunk.get("section") or "")
        if section:
            heading = section.split(" › ")[-1].strip()
            if heading and content.lower().startswith(heading.lower()):
                content = content[len(heading) :].lstrip(" .:-—")
        sentences = [
            sentence.strip()
            for sentence in SENTENCE_SPLIT.split(content)
            if 40 <= len(sentence.strip()) <= 500
            and not re.match(r"^(page|página|página)\s*\d", sentence.strip(), re.IGNORECASE)
            and sentence.strip() != sentence.strip().upper()
        ]
        if not sentences:
            continue
        ranked = sorted(
            sentences,
            key=lambda sentence: (
                len(terms & {word.lower() for word in WORD.findall(sentence)}),
                -len(sentence),
            ),
            reverse=True,
        )
        chosen = " ".join(ranked[0].split())[:420]
        key = chosen[:90].lower()
        if len(chosen) < 40 or key in seen:
            continue
        seen.add(key)
        lines.append(f"- {chosen} [{citation.citation_id}]")
        if len(lines) >= 5:
            break
    if insights and mode == "CONTRADICTIONS":
        lines.append("")
        lines.append("**Contraste de afirmaciones recuperadas:**")
        for insight in insights[:4]:
            lines.append(
                f"- *{insight['classification']}*: «{insight['claim_a'][:220]}» "
                f"frente a «{insight['claim_b'][:220]}». {insight['explanation'][:200]}"
            )
    if not lines:
        return (
            "No hay información suficiente en los fragmentos recuperados para responder "
            "con evidencia. Se recomienda ampliar la consulta o incorporar más documentos."
        )
    header = "Según la evidencia recuperada en la biblioteca:\n\n"
    return header + "\n".join(lines)
