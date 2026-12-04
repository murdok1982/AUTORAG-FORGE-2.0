"""Configuración tipada de AutoRAG-Forge 3.0."""

from __future__ import annotations

import contextlib
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.net import UnsafeEndpointError, parse_loopback_url

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Configuración efectiva. Los valores provienen de .env o del entorno."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    # --- Red ---
    host: str = Field("127.0.0.1", alias="AUTORAG_HOST")
    port: int = Field(8000, alias="AUTORAG_PORT")
    allow_public_bind: bool = Field(False, alias="AUTORAG_ALLOW_PUBLIC_BIND")
    cors_origins_raw: str = Field(
        "http://127.0.0.1:5173,http://localhost:5173", alias="AUTORAG_CORS_ORIGINS"
    )
    api_token: str = Field("", alias="AUTORAG_API_TOKEN")
    rate_limit_per_minute: int = Field(120, alias="AUTORAG_RATE_LIMIT_PER_MINUTE")
    rate_limit_max_keys: int = Field(10000, alias="AUTORAG_RATE_LIMIT_MAX_KEYS")
    session_ttl_minutes: int = Field(480, alias="AUTORAG_SESSION_TTL_MINUTES")

    # --- Rutas ---
    storage_dir_raw: Path = Field(Path("storage"), alias="AUTORAG_STORAGE_DIR")
    inbox_dir_raw: Path = Field(Path("inbox"), alias="AUTORAG_INBOX_DIR")

    # --- Cola ---
    max_concurrent_jobs: int = 1
    max_concurrent_llm_calls: int = 1
    max_embedding_batch_size: int = 8
    job_lease_seconds: int = 120
    job_retry_limit: int = 5
    worker_poll_seconds: float = 1.0
    outbox_lease_seconds: int = 120
    outbox_max_attempts: int = 5
    outbox_backoff_base_seconds: float = 2.0
    outbox_backoff_max_seconds: float = 300.0

    # --- Ollama ---
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_chat_model: str = "qwen2.5:14b"
    ollama_embed_model: str = "bge-m3"
    ollama_embed_fallback_model: str = "nomic-embed-text"
    ollama_vlm_model: str = "qwen2.5vl:7b"
    ollama_rerank_model: str = "BAAI/bge-reranker-v2-m3"
    ollama_timeout_seconds: float = 180.0
    ollama_connect_timeout_seconds: float = 3.0
    ollama_max_retries: int = 2
    ollama_num_ctx: int = 8192

    # --- Ingesta ---
    max_file_size_mb: int = 200
    max_decompression_ratio: int = 100
    ocr_enabled: bool = True
    ocr_min_chars_per_page: int = 80
    vlm_enabled: Literal["auto", "true", "false"] = "auto"
    embedding_dim: int = 512
    max_pdf_pages: int = 5000
    parser_sandbox_enabled: bool = True
    allow_unsafe_parser: bool = Field(False, alias="AUTORAG_ALLOW_UNSAFE_PARSER")
    parser_timeout_seconds: float = 300.0
    parser_memory_limit_mb: int = 3072
    parser_cpu_limit_seconds: int = 600

    # --- Recuperación ---
    rag_top_k: int = 8
    rag_candidates: int = 40
    rag_rrf_k: int = 60
    rag_bm25_weight: float = 1.0
    rag_vector_weight: float = 1.0
    rag_neighbor_expansion: bool = True
    rag_neighbor_limit: int = 4
    rag_parent_child: bool = True
    crosslink_threshold: float = 0.78
    entity_merge_threshold: float = 0.92
    claim_support_threshold: float = 0.60
    claim_partial_threshold: float = 0.35

    # --- Recursos / logs ---
    resource_profile: Literal["ECO", "BALANCED", "PERFORMANCE", "MANUAL"] = "BALANCED"
    log_level: str = "INFO"

    # --- Compatibilidad de tests ---
    worker_enabled: bool = True
    watcher_enabled: bool = True
    qdrant_local: bool = True

    @field_validator("port")
    @classmethod
    def _port_range(cls, value: int) -> int:
        if not 1 <= value <= 65535:
            raise ValueError("AUTORAG_PORT debe estar entre 1 y 65535")
        return value

    @field_validator(
        "max_file_size_mb",
        "embedding_dim",
        "rag_top_k",
        "rag_candidates",
        "outbox_lease_seconds",
        "outbox_max_attempts",
        "outbox_backoff_base_seconds",
        "outbox_backoff_max_seconds",
    )
    @classmethod
    def _positive(cls, value: Any) -> Any:
        if value <= 0:
            raise ValueError("El valor debe ser positivo")
        return value

    @field_validator("rag_bm25_weight", "rag_vector_weight")
    @classmethod
    def _fusion_weight(cls, value: float) -> float:
        if not 0.0 <= value <= 10.0:
            raise ValueError("Los pesos de fusión deben estar entre 0 y 10")
        return value

    @field_validator("claim_support_threshold", "claim_partial_threshold")
    @classmethod
    def _claim_threshold(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("Los umbrales de respaldo deben estar entre 0 y 1")
        return value

    @model_validator(mode="after")
    def _ordered_claim_thresholds(self) -> Settings:
        if self.claim_partial_threshold >= self.claim_support_threshold:
            raise ValueError(
                "claim_partial_threshold debe ser menor que claim_support_threshold"
            )
        return self

    @field_validator("max_decompression_ratio")
    @classmethod
    def _ratio(cls, value: int) -> int:
        if value < 10:
            raise ValueError("MAX_DECOMPRESSION_RATIO debe ser >= 10")
        return value

    @field_validator("host")
    @classmethod
    def _host_value(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or len(cleaned) > 255:
            raise ValueError("AUTORAG_HOST inválido")
        return cleaned

    @field_validator("ollama_base_url")
    @classmethod
    def _ollama_endpoint(cls, value: str) -> str:
        try:
            return parse_loopback_url(value).url
        except UnsafeEndpointError as exc:
            raise ValueError(
                "OLLAMA_BASE_URL debe ser una URL http(s) a loopback real "
                "(127.0.0.1/::1/localhost), sin credenciales ni redirecciones"
            ) from exc

    @model_validator(mode="after")
    def _validate_network(self) -> Settings:
        if not self.is_loopback and not self.allow_public_bind:
            raise ValueError(
                "Exponer la API fuera de loopback requiere AUTORAG_ALLOW_PUBLIC_BIND=true"
            )
        if not self.parser_sandbox_enabled and not self.allow_unsafe_parser:
            raise ValueError(
                "Desactivar el sandbox de parsers requiere "
                "AUTORAG_ALLOW_UNSAFE_PARSER=true de forma explícita"
            )
        return self

    # --- Propiedades derivadas ---
    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins_raw.split(",") if origin.strip()]

    def _resolve(self, raw: Path) -> Path:
        path = raw.expanduser()
        if not path.is_absolute():
            path = REPO_ROOT / path
        return path.resolve()

    @property
    def storage_path(self) -> Path:
        return self._resolve(self.storage_dir_raw)

    @property
    def inbox_path(self) -> Path:
        return self._resolve(self.inbox_dir_raw)

    @property
    def library_path(self) -> Path:
        return self.storage_path / "library"

    @property
    def assets_path(self) -> Path:
        return self.storage_path / "assets"

    @property
    def qdrant_path(self) -> Path:
        return self.storage_path / "qdrant_db"

    @property
    def backups_path(self) -> Path:
        return self.storage_path / "backups"

    @property
    def logs_path(self) -> Path:
        return self.storage_path / "logs"

    @property
    def tmp_path(self) -> Path:
        return self.storage_path / "tmp"

    @property
    def db_path(self) -> Path:
        return self.storage_path / "app.db"

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    def ensure_directories(self) -> None:
        for directory in (
            self.storage_path,
            self.library_path,
            self.assets_path,
            self.qdrant_path,
            self.backups_path,
            self.logs_path,
            self.tmp_path,
            self.inbox_path,
        ):
            directory.mkdir(parents=True, exist_ok=True)
            with contextlib.suppress(OSError):
                # Volúmenes exFAT/NTFS no soportan permisos POSIX; se reporta en doctor.
                os.chmod(directory, 0o700)

    @property
    def is_loopback(self) -> bool:
        return self.host in {"127.0.0.1", "::1", "localhost"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
