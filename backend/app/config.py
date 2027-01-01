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
    secure_web_auth: bool = False
    secure_auth_key_file: str = "/run/vitalink-auth/api-key.txt"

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
    qdrant_collection: str = "emergency_demo_corpus_final_hash"
    qdrant_timeout_seconds: float = Field(default=10.0, gt=0)
    hybrid_search: bool = False
    presidio_enabled: bool = False
    qdrant_auto_init: bool = True
    qdrant_auto_ingest: bool = True

    corpus_version: str = "2.0"
    corpus_dir: str = str(DEFAULT_CORPUS_DIR)
    retrieval_limit: int = Field(default=3, ge=1, le=20)
    retrieval_score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)

    embedding_provider: str = "hash"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dimension: int = Field(default=1024, ge=8, le=8192)
    embedding_device: str = "cpu"
    embedding_batch_size: int = Field(default=16, ge=1, le=256)

    # --- Voice channel (S2-03) -------------------------------------------
    # Speech-to-text: local Whisper through faster-whisper (CTranslate2).
    # Audio is processed in memory only and never persisted or logged.
    voice_stt_enabled: bool = True
    whisper_model: str = "base"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_beam_size: int = Field(default=1, ge=1, le=10)
    whisper_cpu_threads: int = Field(default=0, ge=0, le=64)
    whisper_download_root: str | None = None
    voice_max_upload_bytes: int = Field(default=4_000_000, ge=1_000, le=50_000_000)
    voice_max_audio_seconds: float = Field(default=60.0, gt=0, le=600)
    # Below this average log-probability the transcript is flagged as
    # low-confidence so the interface insists on a manual check.
    voice_low_confidence_logprob: float = -0.8

    # Text-to-speech: local engine only. "espeak" (espeak-ng binary),
    # "piper" (piper-tts + downloaded .onnx voices) or "disabled".
    voice_tts_provider: str = "espeak"
    espeak_binary: str = "espeak-ng"
    espeak_speed_wpm: int = Field(default=150, ge=80, le=400)
    piper_voices_dir: str = str(PROJECT_DIR / "voices")
    piper_voice_fr: str = "fr_FR-siwis-medium"
    piper_voice_ar: str = "ar_JO-kareem-medium"
    piper_voice_en: str = "en_US-lessac-medium"
    tts_max_chars: int = Field(default=4000, ge=1, le=20000)
    tts_timeout_seconds: float = Field(default=30.0, gt=0)

    @field_validator("voice_tts_provider")
    @classmethod
    def _validate_tts_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"espeak", "piper", "disabled"}
        if normalized not in allowed:
            raise ValueError(
                f"VOICE_TTS_PROVIDER must be one of {sorted(allowed)}, got {value!r}"
            )
        return normalized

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
