"""Cliente asíncrono para Ollama con reintentos, timeouts y métricas."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.config import Settings
from app.core.errors import ModelUnavailableError
from app.core.net import parse_loopback_url

logger = logging.getLogger(__name__)


class OllamaModel(BaseModel):
    name: str
    model: str | None = None
    size: int | None = None
    digest: str | None = None
    modified_at: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class OllamaHealth(BaseModel):
    available: bool
    base_url: str
    models: list[OllamaModel] = Field(default_factory=list)
    latency_ms: float | None = None
    error: str | None = None


class ChatResult(BaseModel):
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    done_reason: str | None = None


class OllamaClient:
    """Cliente local. Nunca sale de loopback (validado en Settings)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        # Defensa en profundidad: no confiar en que Settings ya validó.
        endpoint = parse_loopback_url(settings.ollama_base_url)
        self.base_url = endpoint.url
        timeout = httpx.Timeout(
            settings.ollama_timeout_seconds,
            connect=settings.ollama_connect_timeout_seconds,
        )
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
        )
        self._health_cache: OllamaHealth | None = None
        self._health_at = 0.0
        self.metrics: dict[str, float] = {
            "chat_calls": 0,
            "embed_calls": 0,
            "errors": 0,
            "last_latency_ms": 0.0,
        }

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_s: float | None = None,
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(self.settings.ollama_max_retries + 1):
            try:
                response = await self._client.request(
                    method, path, json=json_body, timeout=timeout_s
                )
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise ModelUnavailableError("Respuesta inesperada de Ollama")
                return data
            except (httpx.TransportError, httpx.HTTPStatusError, ValueError) as exc:
                last_error = exc
                if attempt < self.settings.ollama_max_retries:
                    await asyncio.sleep(0.4 * (2**attempt))
        self.metrics["errors"] += 1
        raise ModelUnavailableError(
            f"Ollama no disponible en {self.settings.ollama_base_url}: "
            f"{type(last_error).__name__ if last_error else 'error'}"
        )

    async def health(self, *, force: bool = False, fast: bool = False) -> OllamaHealth:
        now = time.monotonic()
        if not force and self._health_cache and now - self._health_at < 5.0:
            return self._health_cache
        started = time.perf_counter()
        try:
            data = await self._request(
                "GET", "/api/tags", timeout_s=1.0 if fast else None
            )
            models = [OllamaModel(**m) for m in data.get("models", []) if isinstance(m, dict)]
            health = OllamaHealth(
                available=True,
                base_url=self.settings.ollama_base_url,
                models=models,
                latency_ms=round((time.perf_counter() - started) * 1000, 1),
            )
        except ModelUnavailableError as exc:
            health = OllamaHealth(
                available=False,
                base_url=self.settings.ollama_base_url,
                error=str(exc),
            )
        self._health_cache = health
        self._health_at = now
        return health

    async def list_models(self) -> list[OllamaModel]:
        health = await self.health(force=True)
        return health.models

    async def running_models(self) -> list[dict[str, Any]]:
        try:
            data = await self._request("GET", "/api/ps", timeout_s=3.0)
        except ModelUnavailableError:
            return []
        models = data.get("models", [])
        return [m for m in models if isinstance(m, dict)]

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        if not texts:
            return []
        model_name = model or self.settings.ollama_embed_model
        started = time.perf_counter()
        try:
            data = await self._request(
                "POST", "/api/embed", json_body={"model": model_name, "input": texts}
            )
            embeddings = data.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(texts):
                raise ModelUnavailableError("Ollama devolvió embeddings inválidos")
            self.metrics["embed_calls"] += 1
            self.metrics["last_latency_ms"] = round(
                (time.perf_counter() - started) * 1000, 1
            )
            return [[float(v) for v in vector] for vector in embeddings]
        except ModelUnavailableError:
            # Compatibilidad con versiones antiguas de /api/embeddings (una por texto).
            vectors: list[list[float]] = []
            for text in texts:
                data = await self._request(
                    "POST", "/api/embeddings", json_body={"model": model_name, "prompt": text}
                )
                vector = data.get("embedding")
                if not isinstance(vector, list):
                    raise ModelUnavailableError("Embedding inválido de Ollama") from None
                vectors.append([float(v) for v in vector])
            self.metrics["embed_calls"] += 1
            return vectors

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        options: dict[str, Any] | None = None,
        json_format: bool = False,
        temperature: float = 0.2,
    ) -> ChatResult:
        model_name = model or self.settings.ollama_chat_model
        payload: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": self.settings.ollama_num_ctx,
                **(options or {}),
            },
        }
        if json_format:
            payload["format"] = "json"
        started = time.perf_counter()
        data = await self._request("POST", "/api/chat", json_body=payload)
        message = data.get("message") or {}
        content = message.get("content", "") if isinstance(message, dict) else ""
        if not content:
            raise ModelUnavailableError("Respuesta vacía del modelo de chat")
        self.metrics["chat_calls"] += 1
        self.metrics["last_latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        return ChatResult(
            content=str(content),
            model=str(data.get("model", model_name)),
            prompt_tokens=int(data.get("prompt_eval_count", 0) or 0),
            completion_tokens=int(data.get("eval_count", 0) or 0),
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
            done_reason=str(data.get("done_reason")) if data.get("done_reason") else None,
        )


    async def chat_stream(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        options: dict[str, Any] | None = None,
        temperature: float = 0.2,
    ) -> AsyncIterator[str]:
        """Streaming NDJSON de /api/chat. Solo loopback y sin redirecciones."""
        model_name = model or self.settings.ollama_chat_model
        payload = {
            "model": model_name,
            "messages": messages,
            "stream": True,
            "options": {
                "temperature": temperature,
                "num_ctx": self.settings.ollama_num_ctx,
                **(options or {}),
            },
        }
        try:
            async with self._client.stream(
                "POST", "/api/chat", json=payload
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if data.get("error"):
                        raise ModelUnavailableError(str(data["error"])[:300])
                    message = data.get("message") or {}
                    content = message.get("content", "") if isinstance(message, dict) else ""
                    if content:
                        yield str(content)
                    if data.get("done"):
                        break
            self.metrics["chat_calls"] += 1
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            self.metrics["errors"] += 1
            raise ModelUnavailableError(
                f"Streaming de Ollama falló: {type(exc).__name__}"
            ) from exc

    async def chat_json(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        retries: int = 1,
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        for _ in range(retries + 1):
            result = await self.chat(messages, model=model, json_format=True, temperature=0.0)
            try:
                parsed = json.loads(result.content)
                if isinstance(parsed, dict):
                    return parsed
                raise ValueError("JSON no es un objeto")
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = exc
        raise ModelUnavailableError(f"JSON inválido del modelo: {last_error}")

    async def describe_image(
        self, image_path: Path, prompt: str, model: str | None = None
    ) -> str:
        raw = await asyncio.to_thread(image_path.read_bytes)
        data = base64.b64encode(raw).decode("ascii")
        model_name = model or self.settings.ollama_vlm_model
        payload = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt, "images": [data]}],
            "stream": False,
            "options": {"temperature": 0.0, "num_ctx": self.settings.ollama_num_ctx},
        }
        response = await self._request("POST", "/api/chat", json_body=payload)
        message = response.get("message") or {}
        content = message.get("content", "") if isinstance(message, dict) else ""
        if not content:
            raise ModelUnavailableError("El modelo visual no devolvió descripción")
        return str(content)

    async def select_embed_model(self, *, fast: bool = False) -> tuple[str, int] | None:
        """Elige un modelo de embeddings instalado y devuelve (modelo, dimensión)."""
        health = await self.health(force=True, fast=fast)
        if not health.available:
            return None
        installed = {model.name.split(":")[0] for model in health.models} | {
            model.name for model in health.models
        }
        candidates = [
            self.settings.ollama_embed_model,
            self.settings.ollama_embed_fallback_model,
        ]
        for candidate in candidates:
            if candidate in installed or candidate.split(":")[0] in installed:
                try:
                    vectors = await self.embed(["dimensión"], model=candidate)
                    return candidate, len(vectors[0])
                except ModelUnavailableError:
                    continue
        return None

    async def validate_json(self, model_type: type[BaseModel], raw: str) -> BaseModel:
        try:
            return model_type.model_validate_json(raw)
        except ValidationError as exc:
            raise ModelUnavailableError(
                f"Respuesta no válida: {exc.error_count()} errores"
            ) from exc
