"""Environment-driven application configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
DEFAULT_CORPUS_DIR = BACKEND_DIR / "app" / "data" / "demo_corpus"


class Settings(BaseSettings):
    """Runtime settings.

    Every external dependency is optional at startup: the API must stay
    available (in degraded mode) when Ollama or Qdrant are unreachable.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Emergency First-Aid Assistant API"
    app_version: str = "1.0.0"
    environment: str = "local"
    log_level: str = "INFO"
    api_root_path: str = ""

    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    max_message_length: int = Field(default=2000, ge=1, le=10000)
    confidence_threshold: float = Field(default=0.60, ge=0.0, le=1.0)
    session_ttl_seconds: int = Field(default=3600, ge=1)
    session_max_messages: int = Field(default=100, ge=1)

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:14b"
    ollama_alt_model: str = "qwen2.5:3b"
    ollama_timeout_seconds: float = Field(default=30.0, gt=0)
    ollama_health_timeout_seconds: float = Field(default=2.0, gt=0)

    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "emergency_demo_corpus"
    qdrant_timeout_seconds: float = Field(default=10.0, gt=0)
    qdrant_auto_init: bool = True
    qdrant_auto_ingest: bool = True

    corpus_version: str = "1.0"
    corpus_dir: str = str(DEFAULT_CORPUS_DIR)
    retrieval_limit: int = Field(default=3, ge=1, le=20)
    retrieval_score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)

    embedding_provider: str = "hash"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dimension: int = Field(default=1024, ge=8, le=8192)
    embedding_device: str = "cpu"
    embedding_batch_size: int = Field(default=16, ge=1, le=256)

    @field_validator("embedding_provider")
    @classmethod
    def _validate_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"hash", "sentence-transformers"}
        if normalized not in allowed:
            raise ValueError(
                f"EMBEDDING_PROVIDER must be one of {sorted(allowed)}, got {value!r}"
            )
        return normalized

    @field_validator("corpus_version")
    @classmethod
    def _validate_version(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("CORPUS_VERSION must not be empty")
        return cleaned

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def corpus_path(self) -> Path:
        return Path(self.corpus_dir).expanduser().resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
