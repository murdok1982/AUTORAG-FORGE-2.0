from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.core.errors import ModelUnavailableError
from app.llm.ollama import OllamaClient


@pytest.mark.asyncio
async def test_health_and_models(settings) -> None:
    client = OllamaClient(settings)

    async def fake_request(method, path, *, json_body=None, timeout_s=None):  # type: ignore[no-untyped-def]
        assert path == "/api/tags"
        return {
            "models": [
                {
                    "name": "qwen2.5:14b",
                    "size": 9000,
                    "digest": "abc",
                    "details": {"parameter_size": "14B"},
                }
            ]
        }

    client._request = fake_request  # type: ignore[method-assign]
    health = await client.health(force=True)
    assert health.available
    assert [model.name for model in health.models] == ["qwen2.5:14b"]
    await client.close()


@pytest.mark.asyncio
async def test_health_unavailable(settings) -> None:
    client = OllamaClient(settings)
    health = await client.health(force=True)
    assert health.available is False
    assert health.error
    await client.close()


@pytest.mark.asyncio
async def test_embed_and_chat_payloads(settings) -> None:
    client = OllamaClient(settings)

    async def fake_request(method, path, *, json_body=None, timeout_s=None):  # type: ignore[no-untyped-def]
        if path == "/api/embed":
            assert json_body["input"] == ["hola"]
            return {"embeddings": [[0.1, 0.2, 0.3]]}
        if path == "/api/chat":
            assert json_body["messages"][0]["role"] == "user"
            return {
                "message": {"content": "respuesta local"},
                "model": "qwen2.5:14b",
                "prompt_eval_count": 10,
                "eval_count": 4,
            }
        raise AssertionError(path)

    client._request = fake_request  # type: ignore[method-assign]
    vectors = await client.embed(["hola"])
    assert vectors == [[0.1, 0.2, 0.3]]
    result = await client.chat([{"role": "user", "content": "hola"}])
    assert result.content == "respuesta local"
    assert result.prompt_tokens == 10
    assert result.completion_tokens == 4
    await client.close()


@pytest.mark.asyncio
async def test_embed_legacy_fallback(settings) -> None:
    client = OllamaClient(settings)

    async def fake_request(method, path, *, json_body=None, timeout_s=None):  # type: ignore[no-untyped-def]
        if path == "/api/embed":
            raise ModelUnavailableError("no soportado")
        if path == "/api/embeddings":
            return {"embedding": [1.0, 0.0]}
        raise AssertionError(path)

    client._request = fake_request  # type: ignore[method-assign]
    vectors = await client.embed(["x"])
    assert vectors == [[1.0, 0.0]]
    await client.close()


@pytest.mark.asyncio
async def test_chat_json_validates(settings) -> None:
    client = OllamaClient(settings)

    async def fake_chat(messages, *, model=None, options=None, json_format=False, temperature=0.2):  # type: ignore[no-untyped-def]
        from app.llm.ollama import ChatResult

        return ChatResult(content=json.dumps({"entities": []}), model="m")

    client.chat = fake_chat  # type: ignore[method-assign]
    result = await client.chat_json([{"role": "user", "content": "x"}])
    assert result == {"entities": []}
    await client.close()


def test_non_loopback_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, OLLAMA_BASE_URL="http://10.0.0.1:11434")
