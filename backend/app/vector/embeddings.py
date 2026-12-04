"""Embeddings locales: Ollama cuando está disponible, hash determinista como degradación."""

from __future__ import annotations

import hashlib
import logging
import math
import re
import unicodedata
from collections import Counter
from typing import Protocol

from app.config import Settings
from app.core.errors import ModelUnavailableError, ValidationError
from app.llm.ollama import OllamaClient
from app.vector.validation import validate_batch

logger = logging.getLogger(__name__)
_WORD = re.compile(r"\w+", re.UNICODE)


class Embedder(Protocol):
    @property
    def version(self) -> str: ...

    @property
    def dim(self) -> int: ...

    @property
    def backend(self) -> str: ...

    @property
    def is_fallback(self) -> bool: ...

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder:
    """Embedding determinista por n-gramas hasheados. Sin semántica de modelo, pero real."""

    backend = "hash"
    is_fallback = True

    def __init__(self, dim: int = 512) -> None:
        self._dim = dim

    @property
    def version(self) -> str:
        return f"hash-{self._dim}-v1"

    @property
    def dim(self) -> int:
        return self._dim

    @staticmethod
    def _normalize(text: str) -> str:
        decomposed = unicodedata.normalize("NFKD", text.lower())
        return "".join(ch for ch in decomposed if not unicodedata.combining(ch))

    def _vector(self, text: str) -> list[float]:
        normalized = self._normalize(text)
        features: Counter[str] = Counter()
        words = [w for w in _WORD.findall(normalized) if len(w) > 1]
        features.update({f"w:{word}": 1 for word in words})
        compact = re.sub(r"\s+", " ", normalized)
        for n in (3, 4, 5):
            for index in range(max(0, len(compact) - n + 1)):
                features[f"c{n}:{compact[index:index + n]}"] += 1
        vector = [0.0] * self._dim
        for feature, count in features.items():
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self._dim
            sign = 1.0 if digest[4] & 1 else -1.0
            weight = (1.0 + math.log(count)) * (1.0 if feature.startswith("w:") else 0.45)
            vector[idx] += sign * weight
        norm = math.sqrt(sum(value * value for value in vector))
        if norm > 0:
            vector = [value / norm for value in vector]
        return vector

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]


class OllamaEmbedder:
    backend = "ollama"
    is_fallback = False

    def __init__(self, client: OllamaClient, model: str, dim: int, batch_size: int = 8) -> None:
        self.client = client
        self.model = model
        self._dim = dim
        self.batch_size = batch_size

    @property
    def version(self) -> str:
        safe_model = re.sub(r"[^a-zA-Z0-9_.-]+", "-", self.model.replace(":", "-"))
        return f"ollama-{safe_model}-{self._dim}"

    @property
    def dim(self) -> int:
        return self._dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            result = await self.client.embed(batch, model=self.model)
            if len(result) != len(batch):
                raise ModelUnavailableError(
                    f"El modelo {self.model} devolvió {len(result)} embeddings "
                    f"para {len(batch)} textos"
                )
            validate_batch(
                result,
                expected_count=len(batch),
                dim=self._dim,
                model=self.model,
                version=self.version,
            )
            vectors.extend(result)
        return vectors


class EmbeddingEngine:
    """Selecciona backend al arrancar y expone versión/dimensión para el índice."""

    def __init__(self, settings: Settings, client: OllamaClient) -> None:
        self.settings = settings
        self.client = client
        self._embedder: Embedder = HashingEmbedder(settings.embedding_dim)
        self._ready = False
        self.last_error: str | None = None

    async def initialize(self) -> None:
        if self._ready:
            return
        try:
            selected = await self.client.select_embed_model(fast=True)
        except ModelUnavailableError as exc:
            selected = None
            self.last_error = str(exc)
        if selected:
            model, dim = selected
            self._embedder = OllamaEmbedder(
                self.client, model, dim, self.settings.max_embedding_batch_size
            )
        else:
            self._embedder = HashingEmbedder(self.settings.embedding_dim)
        self._ready = True
        logger.info(
            "Embeddings inicializados",
            extra={"extra_data": {"backend": self.backend, "version": self.version}},
        )

    async def refresh(self) -> str:
        self._ready = False
        await self.initialize()
        return self.version

    @property
    def embedder(self) -> Embedder:
        return self._embedder

    @property
    def version(self) -> str:
        return self._embedder.version

    @property
    def dim(self) -> int:
        return self._embedder.dim

    @property
    def backend(self) -> str:
        return self._embedder.backend

    @property
    def is_fallback(self) -> bool:
        return self._embedder.is_fallback

    @property
    def digest(self) -> str:
        """Identidad estable de la configuración de embeddings del índice."""
        payload = f"{self.version}|{self.dim}|{self.backend}".encode()
        return hashlib.sha256(payload).hexdigest()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not self._ready:
            await self.initialize()
        if not texts:
            return []
        vectors = await self._embedder.embed(texts)
        try:
            validate_batch(
                vectors,
                expected_count=len(texts),
                dim=self.dim,
                model=self.version,
                version=self.version,
            )
        except ValidationError as exc:
            self.last_error = str(exc)
            raise
        self.last_error = None
        return vectors

    async def embed_one(self, text: str) -> list[float]:
        vectors = await self.embed([text])
        if not vectors:
            raise ModelUnavailableError("No se pudo calcular el embedding")
        return vectors[0]
