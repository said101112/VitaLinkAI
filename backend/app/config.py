"""Environment-driven application configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
DEFAULT_CORPUS_DIR = BACKEND_DIR / "app" / "data" / "demo_corpus"
DEFAULT_REFERENCE_CORPUS_DIR = BACKEND_DIR / "app" / "data" / "reference_corpus"
DEFAULT_PDF_REFERENCES_DIR = PROJECT_DIR / "docs" / "references"

GROQ_DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"
OPENCODE_DEFAULT_BASE_URL = "https://opencode.ai/inference/openai/v1"
OPENCODE_DEFAULT_MODELS_URL = "https://opencode.ai/inference/v1/models"
OPENCODE_DEFAULT_MODEL = "deepseek-v4.1-flash"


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

    # LLM provider: "ollama" (local), "groq", "opencode" or
    # "openai_compatible" (custom base URL + key + model).
    llm_provider: str = "ollama"
    llm_api_key: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_health_timeout_seconds: float = Field(default=5.0, gt=0)
    groq_api_key: str | None = None
    opencode_api_key: str | None = None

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
    reference_corpus_dir: str = str(DEFAULT_REFERENCE_CORPUS_DIR)
    pdf_references_dir: str = str(DEFAULT_PDF_REFERENCES_DIR)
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

    @field_validator("llm_provider")
    @classmethod
    def _validate_llm_provider(cls, value: str) -> str:
        normalized = value.strip().lower().replace("-", "_")
        if normalized == "openai":
            normalized = "openai_compatible"
        allowed = {"ollama", "groq", "opencode", "openai_compatible"}
        if normalized not in allowed:
            raise ValueError(
                f"LLM_PROVIDER must be one of {sorted(allowed)}, got {value!r}"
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

    @property
    def reference_corpus_path(self) -> Path:
        return Path(self.reference_corpus_dir).expanduser().resolve()

    @property
    def pdf_references_path(self) -> Path:
        return Path(self.pdf_references_dir).expanduser().resolve()

    @staticmethod
    def _clean(value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @property
    def effective_llm_api_key(self) -> str | None:
        explicit = self._clean(self.llm_api_key)
        if explicit:
            return explicit
        if self.llm_provider == "groq":
            return self._clean(self.groq_api_key)
        if self.llm_provider == "opencode":
            return self._clean(self.opencode_api_key)
        return None

    @property
    def effective_llm_base_url(self) -> str | None:
        explicit = self._clean(self.llm_base_url)
        if explicit:
            return explicit.rstrip("/")
        if self.llm_provider == "groq":
            return GROQ_DEFAULT_BASE_URL
        if self.llm_provider == "opencode":
            return OPENCODE_DEFAULT_BASE_URL
        return None

    @property
    def effective_llm_model(self) -> str:
        if self.llm_provider == "ollama":
            return self.ollama_model
        explicit = self._clean(self.llm_model)
        if explicit:
            return explicit
        if self.llm_provider == "groq":
            return GROQ_DEFAULT_MODEL
        if self.llm_provider == "opencode":
            return OPENCODE_DEFAULT_MODEL
        return ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
