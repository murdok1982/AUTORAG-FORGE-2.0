from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.llm.ollama import ChatResult
from app.rag.answer import AnswerEngine, extractive_answer


def _chunk(
    chunk_id: str,
    content: str,
    *,
    doc_id: str = "doc_1",
    section: str | None = None,
    chunk_type: str = "text",
) -> dict:
    return {
        "id": chunk_id,
        "doc_id": doc_id,
        "content": content,
        "section": section,
        "chunk_type": chunk_type,
        "page_start": 1,
        "page_end": 1,
        "doc_title": "Manual",
    }


def _engine(
    available: bool = False, answer: str = "respuesta del modelo [CIT-001]"
) -> AnswerEngine:
    class FakeLLM:
        async def health(self, **kwargs):
            return SimpleNamespace(available=available, models=[])

        async def chat(self, *args, **kwargs):
            return ChatResult(content=answer, model="fake:1b")

        async def chat_stream(self, *args, **kwargs):
            for token in ["respuesta ", "del ", "modelo [CIT-001]"]:
                yield token

    container = SimpleNamespace(llm=FakeLLM(), llm_semaphore=asyncio.Semaphore(1))
    return AnswerEngine(container)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_generate_without_evidence_returns_guard() -> None:
    result = await _engine().generate("¿Qué dice?", [])
    assert result["engine"] == "guard-no-evidence"
    assert result["model"] is None
    assert "No hay información" in result["answer"]


def test_extractive_answer_selects_relevant_sentence_with_citation() -> None:
    chunks = [
        _chunk(
            "chk_1",
            "La recuperación híbrida combina BM25 y vectores para mejorar la precisión. "
            "Otra frase secundaria sin relación directa con la consulta planteada.",
        )
    ]
    answer = extractive_answer("¿Cómo funciona la recuperación híbrida?", chunks)
    assert "Según la evidencia" in answer
    assert "[CIT-001]" in answer
    assert "BM25" in answer


def test_extractive_answer_deduplicates_and_ignores_noise() -> None:
    sentence = "La recuperación híbrida combina búsqueda léxica y vectorial."
    chunks = [
        _chunk("chk_1", f"{sentence} {sentence}"),
        _chunk("chk_2", sentence),
        _chunk("chk_3", "page 12 dedicatoria", chunk_type="text"),
        _chunk("chk_4", "TEXTO TODO EN MAYÚSCULAS SIN VALOR NARRATIVO"),
    ]
    answer = extractive_answer("recuperación híbrida", chunks)
    assert answer.count("La recuperación híbrida combina búsqueda léxica y vectorial.") >= 1


def test_extractive_answer_without_usable_sentences_declares_insufficiency() -> None:
    chunks = [_chunk("chk_1", "corto")]
    answer = extractive_answer("pregunta", chunks)
    assert "No hay información suficiente" in answer


def test_extractive_answer_contrast_mode_adds_insights() -> None:
    chunks = [_chunk("chk_1", "La evidencia afirma que el sistema es local y verificable.")]
    insights = [
        {
            "classification": "contradiction",
            "claim_a": "El sistema es local.",
            "claim_b": "El sistema requiere nube.",
            "explanation": "Los documentos difieren en el despliegue.",
        }
    ]
    answer = extractive_answer(
        "¿Es local?", chunks, mode="CONTRADICTIONS", insights=insights
    )
    assert "Contraste de afirmaciones" in answer
    assert "contradiction" in answer


@pytest.mark.asyncio
async def test_generate_uses_ollama_when_available() -> None:
    chunks = [_chunk("chk_1", "La evidencia sostiene que el cifrado es local.")]
    result = await _engine(available=True).generate("¿Dónde se cifra?", chunks, coverage=0.5)
    assert result["engine"] == "ollama"
    assert result["model"] == "fake:1b"
    assert any("modelo local" in limitation for limitation in result["limitations"])


@pytest.mark.asyncio
async def test_generate_falls_back_when_llm_fails() -> None:
    class FailingLLM:
        async def health(self, **kwargs):
            return SimpleNamespace(available=True, models=[])

        async def chat(self, *args, **kwargs):
            raise RuntimeError("modelo caído")

    container = SimpleNamespace(llm=FailingLLM(), llm_semaphore=asyncio.Semaphore(1))
    engine = AnswerEngine(container)  # type: ignore[arg-type]
    chunks = [_chunk("chk_1", "La evidencia sostiene que el cifrado es local.")]
    result = await engine.generate("¿Dónde se cifra?", chunks)
    assert result["engine"] == "extractive_fallback"
    assert result["model"] == "extractive-v1"


@pytest.mark.asyncio
async def test_stream_without_evidence_emits_guard_done() -> None:
    events = [event async for event in _engine().stream("pregunta", [])]
    assert events[0]["event"] == "tokens"
    assert events[-1]["event"] == "done"
    assert events[-1]["data"]["engine"] == "guard-no-evidence"


@pytest.mark.asyncio
async def test_stream_extractive_and_ollama_paths() -> None:
    chunks = [_chunk("chk_1", "La evidencia sostiene que el cifrado es local.")]
    extractive = [event async for event in _engine().stream("¿cifrado?", chunks)]
    assert extractive[-1]["data"]["engine"] == "extractive_fallback"
    ollama = [event async for event in _engine(available=True).stream("¿cifrado?", chunks)]
    assert ollama[-1]["data"]["engine"] == "ollama"
    assert ollama[-1]["data"]["answer"] == "respuesta del modelo [CIT-001]"
