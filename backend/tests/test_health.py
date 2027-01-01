"""Test 1: health endpoint and degraded modes."""

from __future__ import annotations

from app.services.ollama_service import OllamaHealth
from app.services.qdrant_service import QdrantService

from conftest import BrokenQdrantClient


def test_health_returns_valid_response(seeded):
    client, _ = seeded
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"healthy", "degraded"}
    assert body["services"]["api"] == "available"
    assert body["services"]["ollama"] in {"available", "unavailable", "model_missing"}
    assert body["services"]["qdrant"] in {"available", "unavailable"}
    assert body["ollama_model"]
    assert body["collection"] == "emergency_demo_corpus"
    assert "timestamp" in body


def test_health_ok_when_all_services_available(seeded):
    client, _ = seeded
    body = client.get("/health").json()
    assert body["status"] == "healthy"
    assert body["services"] == {
        "api": "available",
        "ollama": "available",
        "qdrant": "available",
    }


def test_health_degrades_when_ollama_unavailable(build_client, fake_ollama_factory):
    fake = fake_ollama_factory(
        health=OllamaHealth(available=False, detail="connection refused")
    )
    client, _ = build_client(ollama=fake)
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["services"]["api"] == "available"
    assert body["services"]["ollama"] == "unavailable"


def test_health_reports_missing_model(build_client, fake_ollama_factory):
    fake = fake_ollama_factory(
        health=OllamaHealth(
            available=True,
            model_available=False,
            detail="model missing",
            models=[],
        )
    )
    client, _ = build_client(ollama=fake)
    body = client.get("/health").json()
    assert body["status"] == "degraded"
    assert body["services"]["ollama"] == "model_missing"


def test_health_degrades_when_qdrant_unavailable(
    make_settings, fake_ollama_factory, build_client
):
    settings = make_settings()
    broken = QdrantService(settings, client=BrokenQdrantClient())
    client, _ = build_client(
        settings=settings,
        qdrant=broken,
        ollama=fake_ollama_factory(),
        seed=False,
        prepare_collection=False,
    )
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["services"]["qdrant"] == "unavailable"
    assert body["services"]["api"] == "available"


def test_liveness_does_not_require_services(build_client):
    client, _ = build_client(seed=False, prepare_collection=False)
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_health_exposes_active_llm_provider(build_client, fake_ollama_factory):
    client, _ = build_client(
        ollama=fake_ollama_factory(),
        llm_provider="groq",
        llm_api_key="gsk_test",
        llm_model="openai/gpt-oss-20b",
    )
    body = client.get("/health").json()
    assert body["llm_provider"] == "groq"
    assert body["ollama_model"] == "openai/gpt-oss-20b"
