from __future__ import annotations

import pytest

from app.rag.answer import AnswerEngine, extractive_answer

CHUNKS = [
    {
        "id": "chk_1",
        "doc_id": "doc_1",
        "doc_title": "Manual",
        "section": "RRF",
        "page_start": 2,
        "page_end": 2,
        "content": (
            "La fusión RRF combina las listas de recuperación léxica y vectorial. "
            "El resultado se ordena de forma determinista y conserva la evidencia."
        ),
    },
    {
        "id": "chk_2",
        "doc_id": "doc_2",
        "doc_title": "Guía",
        "section": "Citas",
        "page_start": 5,
        "page_end": 5,
        "content": (
            "Cada respuesta debe incluir citas verificables que apunten a fragmentos reales."
        ),
    },
]


@pytest.mark.asyncio
async def test_no_evidence_guard(container) -> None:
    engine = AnswerEngine(container)
    result = await engine.generate("¿Qué es RRF?", [], coverage=0.0)
    assert result["engine"] == "guard-no-evidence"
    assert "No hay información suficiente" in result["answer"]
    assert result["limitations"]


def test_extractive_answer_includes_markers() -> None:
    answer = extractive_answer("fusión RRF citas verificables", CHUNKS)
    assert "CIT-001" in answer
    assert "RRF" in answer or "citas" in answer.lower()
    assert answer.startswith("Según la evidencia recuperada")


def test_extractive_answer_without_overlap_still_returns_evidence() -> None:
    answer = extractive_answer("zzzz", CHUNKS)
    assert "CIT-" in answer


def test_extractive_answer_empty_chunks() -> None:
    answer = extractive_answer("cualquier cosa", [])
    assert "No hay información suficiente" in answer
