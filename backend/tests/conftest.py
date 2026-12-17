"""Shared pytest fixtures: fake Ollama, in-memory Qdrant, test API clients."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from qdrant_client import QdrantClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.container import ServiceContainer  # noqa: E402
from app.services.corpus_service import CorpusService  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.ollama_service import OllamaHealth  # noqa: E402
from app.services.qdrant_service import QdrantService  # noqa: E402


def make_classification_payload(
    category: str = "EXTERNAL_BLEEDING",
    language: str = "FR",
    confidence: float = 0.92,
    observations: list[dict[str, Any]] | None = None,
    uncertainty: bool = False,
    clarification_required: bool = False,
) -> dict[str, Any]:
    if observations is None:
        observations = (
            []
            if category == "UNKNOWN"
            else [
                {
                    "field": "reported_symptom",
                    "value": "A fact explicitly stated by the user",
                    "status": "KNOWN",
                }
            ]
        )
    return {
        "category": category,
        "language": language,
        "confidence": confidence,
        "observations": observations,
        "uncertainty": uncertainty,
        "clarification_required": clarification_required,
    }


class FakeOllama:
    def __init__(
        self,
        response: str | list[str] | Any | None = None,
        error: Exception | None = None,
        health: OllamaHealth | Any | None = None,
    ) -> None:
        self._response = response
        self._responses = list(response) if isinstance(response, list) else None
        self._error = error
        self._health = health or OllamaHealth(
            available=True, model_available=True, models=["fake:latest"]
        )
        self.calls = 0
        self.system_prompt: str | None = None
        self.user_prompt: str | None = None

    async def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        self.system_prompt = system_prompt
        self.user_prompt = user_prompt
        if self._error is not None:
            raise self._error
        if self._responses is not None:
            index = min(self.calls - 1, len(self._responses) - 1)
            return self._responses[index]
        if callable(self._response):
            result = self._response(self.calls)
            if isinstance(result, Exception):
                raise result
            return result
        if self._response is None:
            return json.dumps(make_classification_payload())
        return self._response

    async def check_health(self) -> OllamaHealth:
        if callable(self._health):
            return self._health()
        return self._health

    async def close(self) -> None:
        return None


class BrokenQdrantClient:
    """Minimal client stub that fails on every network operation."""

    def __init__(self) -> None:
        self._error = ConnectionError("qdrant is down")

    def get_collections(self) -> Any:
        raise self._error

    def collection_exists(self, _: str) -> bool:
        raise self._error

    def query_points(self, **_kwargs: Any) -> Any:
        raise self._error

    def scroll(self, **_kwargs: Any) -> Any:
        raise self._error

    def upsert(self, **_kwargs: Any) -> Any:
        raise self._error

    def create_payload_index(self, **_kwargs: Any) -> Any:
        raise self._error

    def create_collection(self, **_kwargs: Any) -> Any:
        raise self._error

    def get_collection(self, _: str) -> Any:
        raise self._error

    def delete_collection(self, _: str) -> Any:
        raise self._error


@pytest.fixture
def make_settings():
    def _make(**overrides: Any) -> Settings:
        defaults: dict[str, Any] = {
            "_env_file": None,
            "environment": "test",
            "log_level": "CRITICAL",
            "qdrant_auto_init": False,
            "qdrant_auto_ingest": False,
            "embedding_provider": "hash",
            "embedding_dimension": 64,
            "ollama_base_url": "http://127.0.0.1:9",
            "qdrant_url": "http://127.0.0.1:9",
            "ollama_timeout_seconds": 0.2,
            "ollama_health_timeout_seconds": 0.2,
            "qdrant_timeout_seconds": 0.2,
        }
        defaults.update(overrides)
        return Settings(**defaults)

    return _make


@pytest.fixture
def fake_ollama_factory():
    def _make(**kwargs: Any) -> FakeOllama:
        return FakeOllama(**kwargs)

    return _make


@pytest.fixture
def classification_payload():
    return make_classification_payload


@pytest.fixture
def build_client(make_settings, fake_ollama_factory):
    clients: list[TestClient] = []

    def _build(
        *,
        settings: Settings | None = None,
        ollama: Any | None = None,
        qdrant: QdrantService | None = None,
        seed: bool = True,
        prepare_collection: bool = True,
        **settings_overrides: Any,
    ):
        active_settings = settings or make_settings(**settings_overrides)
        embeddings = EmbeddingService(active_settings)
        active_qdrant = (
            qdrant
            if qdrant is not None
            else QdrantService(active_settings, client=QdrantClient(":memory:"))
        )
        corpus = CorpusService(active_settings)
        if seed:
            load_result = corpus.load_documents()
            assert not load_result.issues, load_result.issues
            corpus.ingest(load_result.documents, embeddings, active_qdrant)
        elif prepare_collection:
            active_qdrant.ensure_collection(embeddings.dimension)
        active_ollama = ollama if ollama is not None else fake_ollama_factory()
        container = ServiceContainer(
            active_settings,
            ollama=active_ollama,
            embeddings=embeddings,
            qdrant=active_qdrant,
            corpus=corpus,
        )
        app = create_app(active_settings, container)
        test_client = TestClient(app)
        test_client.__enter__()
        clients.append(test_client)
        return test_client, container

    yield _build

    for test_client in clients:
        try:
            test_client.__exit__(None, None, None)
        except Exception:
            pass


@pytest.fixture
def seeded(build_client):
    return build_client()
