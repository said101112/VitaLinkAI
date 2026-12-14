"""Test 2 and session lifecycle behaviour."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app
from app.services.container import ServiceContainer


def test_create_session_without_payload(seeded):
    client, _ = seeded
    response = client.post("/sessions")
    assert response.status_code == 201
    body = response.json()
    assert body["session_id"]
    assert body["language"] == "UNKNOWN"
    assert body["current_state"] == "S0_WELCOME"
    assert body["created_at"]
    assert body["expires_at"]


def test_create_session_with_preferred_language(seeded):
    client, _ = seeded
    response = client.post("/sessions", json={"preferred_language": "AR"})
    assert response.status_code == 201
    assert response.json()["language"] == "AR"


def test_create_session_rejects_invalid_language(seeded):
    client, _ = seeded
    response = client.post("/sessions", json={"preferred_language": "EN"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_get_session(seeded):
    client, _ = seeded
    session_id = client.post("/sessions").json()["session_id"]
    response = client.get(f"/sessions/{session_id}")
    assert response.status_code == 200
    assert response.json()["session_id"] == session_id


def test_message_processing_and_session_summary(seeded):
    client, _ = seeded
    session_id = client.post("/sessions", json={"preferred_language": "FR"}).json()[
        "session_id"
    ]
    response = client.post(
        f"/sessions/{session_id}/messages",
        json={"content": "Une personne saigne beaucoup au niveau du bras."},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "S5_END"
    assert body["classification"]["category"] == "EXTERNAL_BLEEDING"

    summary = client.get(f"/sessions/{session_id}/summary")
    assert summary.status_code == 200
    summary_body = summary.json()
    assert summary_body["message_count"] == 1
    assert summary_body["current_state"] == "S5_END"
    assert summary_body["last_category"] == "EXTERNAL_BLEEDING"
    assert summary_body["last_language"] == "FR"
    assert summary_body["observations"]
    assert summary_body["observations"][0]["status"] == "KNOWN"


def test_invalid_session_identifier(seeded):
    client, _ = seeded
    response = client.get("/sessions/not-a-uuid/summary")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unknown_session_is_404(seeded):
    client, _ = seeded
    missing = uuid4()
    response = client.get(f"/sessions/{missing}/summary")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SESSION_NOT_FOUND"


def test_expired_session_is_410(seeded):
    client, container = seeded
    session_id = client.post("/sessions").json()["session_id"]
    record = container.sessions.get(__import__("uuid").UUID(session_id))
    record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)

    assert client.get(f"/sessions/{session_id}/summary").status_code == 410
    message = client.post(
        f"/sessions/{session_id}/messages", json={"content": "Bonjour"}
    )
    assert message.status_code == 410
    assert message.json()["error"]["code"] == "SESSION_EXPIRED"


def test_delete_session(seeded):
    client, _ = seeded
    session_id = client.post("/sessions").json()["session_id"]
    response = client.delete(f"/sessions/{session_id}")
    assert response.status_code == 204
    assert client.get(f"/sessions/{session_id}").status_code == 404


def test_blank_message_is_rejected(seeded):
    client, _ = seeded
    session_id = client.post("/sessions").json()["session_id"]
    response = client.post(
        f"/sessions/{session_id}/messages", json={"content": "   "}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_too_long_message_is_rejected(seeded):
    client, _ = seeded
    session_id = client.post("/sessions").json()["session_id"]
    response = client.post(
        f"/sessions/{session_id}/messages", json={"content": "a" * 2001}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_configured_max_message_length_is_enforced(build_client):
    client, _ = build_client(max_message_length=10)
    session_id = client.post("/sessions").json()["session_id"]
    response = client.post(
        f"/sessions/{session_id}/messages", json={"content": "a" * 11}
    )
    assert response.status_code == 422


def test_conversation_can_continue(seeded):
    client, _ = seeded
    session_id = client.post("/sessions", json={"preferred_language": "FR"}).json()[
        "session_id"
    ]
    first = client.post(
        f"/sessions/{session_id}/messages",
        json={"content": "Une personne saigne au bras."},
    )
    second = client.post(
        f"/sessions/{session_id}/messages",
        json={"content": "La personne est consciente."},
    )
    assert first.status_code == 200
    assert second.status_code == 200
    summary = client.get(f"/sessions/{session_id}/summary").json()
    assert summary["message_count"] == 2


def test_session_message_limit(build_client):
    client, _ = build_client(session_max_messages=1)
    session_id = client.post("/sessions").json()["session_id"]
    first = client.post(
        f"/sessions/{session_id}/messages",
        json={"content": "Une personne saigne au bras."},
    )
    assert first.status_code == 200
    second = client.post(
        f"/sessions/{session_id}/messages",
        json={"content": "Encore une information."},
    )
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "SESSION_MESSAGE_LIMIT"


def test_app_starts_when_both_external_services_are_down(build_client):
    from conftest import BrokenQdrantClient, FakeOllama
    from app.services.ollama_service import OllamaHealth
    from app.services.qdrant_service import QdrantService

    fake = FakeOllama(health=OllamaHealth(available=False))
    client, container = build_client(ollama=fake, prepare_collection=False)
    broken = QdrantService(
        container.settings, client=BrokenQdrantClient()
    )
    app = create_app(container.settings, ServiceContainer(
        container.settings,
        ollama=fake,
        embeddings=container.embeddings,
        qdrant=broken,
        corpus=container.corpus,
    ))
    with TestClient(app) as degraded_client:
        health = degraded_client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "degraded"
        session = degraded_client.post("/sessions")
        assert session.status_code == 201
        response = degraded_client.post(
            f"/sessions/{session.json()['session_id']}/messages",
            json={"content": "Une personne saigne au bras."},
        )
        assert response.status_code == 200
        assert response.json()["source_type"] == "FALLBACK"
