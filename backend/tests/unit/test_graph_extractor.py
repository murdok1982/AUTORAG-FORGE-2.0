from __future__ import annotations

import pytest

from app.graph.extractor import GraphExtractor, normalize_name
from app.llm.ollama import OllamaClient


def test_normalize_name() -> None:
    assert normalize_name("  GraphRAG  ") == "graphrag"
    assert normalize_name("Recuperación Híbrida") == "recuperacion hibrida"
    assert normalize_name("A B, C!") == "a b c"


@pytest.mark.asyncio
async def test_heuristic_extraction(settings) -> None:
    client = OllamaClient(settings)
    extractor = GraphExtractor(client)
    content = (
        "GraphRAG influye en Knowledge Graph y mejora la precisión del sistema. "
        "GraphRAG conecta entidades de distintos documentos. "
        "Knowledge Graph organiza los conceptos y sus relaciones."
    )
    extraction = extractor._extract_heuristic(
        {"id": "chk_1", "content": content, "page_start": 3}
    )
    names = {entity.name for entity in extraction.entities}
    assert "GraphRAG" in names
    assert any("Knowledge" in name for name in names)
    assert extraction.model == "heuristic-v1"
    assert extraction.claims
    assert all(claim.text for claim in extraction.claims)
    relation_types = {relation.relation_type for relation in extraction.relations}
    assert "influence" in relation_types or "association" in relation_types
    for entity in extraction.entities:
        assert entity.confidence > 0
        assert entity.evidence
        assert entity.page == 3
    await client.close()


@pytest.mark.asyncio
async def test_llm_extraction_is_validated(settings, monkeypatch) -> None:
    client = OllamaClient(settings)

    async def fake_health(*args, **kwargs):  # type: ignore[no-untyped-def]
        from app.llm.ollama import OllamaHealth

        return OllamaHealth(available=True, base_url="http://127.0.0.1:11434")

    async def fake_chat(messages, **kwargs):  # type: ignore[no-untyped-def]
        from app.llm.ollama import ChatResult

        return ChatResult(
            content=(
                '{"entities":[{"name":"GraphRAG","type":"method"},'
                '{"name":"Knowledge Graph","type":"concept"}],'
                '"relations":[{"source":"GraphRAG","target":"Knowledge Graph",'
                '"type":"dependency"}],"claims":[{"text":"GraphRAG depende del grafo."}]}'
            ),
            model="m",
        )

    monkeypatch.setattr(client, "health", fake_health)
    monkeypatch.setattr(client, "chat", fake_chat)
    extractor = GraphExtractor(client)
    results = await extractor.extract(
        [{"id": "chk_1", "content": "texto", "page_start": 1}]
    )
    assert results[0].model == "ollama-v1"
    assert len(results[0].entities) == 2
    assert results[0].relations[0].relation_type == "dependency"
    await client.close()


@pytest.mark.asyncio
async def test_invalid_llm_json_falls_back(settings, monkeypatch) -> None:
    client = OllamaClient(settings)

    async def fake_health(*args, **kwargs):  # type: ignore[no-untyped-def]
        from app.llm.ollama import OllamaHealth

        return OllamaHealth(available=True, base_url="http://127.0.0.1:11434")

    async def fake_chat(messages, **kwargs):  # type: ignore[no-untyped-def]
        from app.llm.ollama import ChatResult

        return ChatResult(content="no es json", model="m")

    monkeypatch.setattr(client, "health", fake_health)
    monkeypatch.setattr(client, "chat", fake_chat)
    extractor = GraphExtractor(client)
    results = await extractor.extract(
        [
            {
                "id": "chk_1",
                "content": "GraphRAG mejora el sistema. GraphRAG conecta datos.",
                "page_start": 1,
            }
        ]
    )
    assert results[0].model == "heuristic-v1"
    await client.close()
