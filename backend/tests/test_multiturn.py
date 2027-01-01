"""Multi-turn context tests on fictional examples.

Scenarios are entirely fictional and use the in-memory fake Ollama and
in-memory Qdrant fixtures:

1. Clarification, then a one-word answer ("bras") resolves the dialogue.
2. A language-neutral short answer inherits the conversation language.
3. UNKNOWN observations never overwrite explicitly stated KNOWN facts.
4. Repeated ambiguous answers stay in safe clarification without new facts.
5. A deterministic fallback on a follow-up invents no observation.
"""

from __future__ import annotations

import json
from uuid import UUID

from app.agents import workflow as workflow_module
from app.agents.state import merge_explicit_observations
from app.models.enums import EmergencyCategory, LanguageCode, ObservationStatus
from app.models.schemas import Observation
from app.services.nlp_service import ConversationContext, build_user_prompt
from app.services.ollama_service import OllamaUnavailableError

from conftest import make_classification_payload


def _new_session(client, language: str = "FR") -> str:
    response = client.post("/sessions", json={"preferred_language": language})
    assert response.status_code == 201
    return response.json()["session_id"]


def _send(client, session_id: str, content: str):
    return client.post(
        f"/sessions/{session_id}/messages", json={"content": content}
    )


def test_follow_up_short_answer_uses_conversation_context(
    build_client, fake_ollama_factory
):
    clarification = make_classification_payload(
        category="UNKNOWN",
        language="FR",
        confidence=0.1,
        observations=[],
        uncertainty=True,
        clarification_required=True,
    )
    resolved = make_classification_payload(
        category="EXTERNAL_BLEEDING",
        language="FR",
        confidence=0.94,
        observations=[
            {
                "field": "bleeding_location",
                "value": "bras",
                "status": "KNOWN",
            }
        ],
    )
    fake = fake_ollama_factory(response=[json.dumps(clarification), json.dumps(resolved)])
    client, container = build_client(ollama=fake)
    session_id = _new_session(client)

    first = _send(client, session_id, "Quelqu'un ne va pas bien.")
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["source_type"] == "CLARIFICATION"
    assert first_body["fallback_reason"] == "UNKNOWN_CATEGORY"
    assert first_body["document"] is None
    assert "S3_SELECTION" not in first_body["states_visited"]
    record = container.sessions.get(UUID(session_id))
    assert record.awaiting_clarification is True
    assert record.observations == {}

    second = _send(client, session_id, "bras")
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["source_type"] == "RETRIEVED_DEMO"
    assert second_body["classification"]["category"] == "EXTERNAL_BLEEDING"
    assert second_body["document"]["document_id"] == "DEMO-007"
    assert second_body["states_visited"] == [
        "S1_INTERPRETATION",
        "S2_VALIDATION",
        "S3_SELECTION",
        "S4_RESPONSE",
        "S5_END",
    ]
    assert second_body["classification"]["observations"] == [
        {"field": "bleeding_location", "value": "bras", "status": "KNOWN"}
    ]

    assert fake.calls == 2
    assert '"awaiting_clarification": true' in fake.user_prompt
    assert '"previous_language": "FR"' in fake.user_prompt
    assert '"turn_index": 2' in fake.user_prompt
    assert "bras" in fake.user_prompt

    summary = client.get(f"/sessions/{session_id}/summary").json()
    assert summary["message_count"] == 2
    assert summary["last_category"] == "EXTERNAL_BLEEDING"
    assert summary["observations"] == [
        {"field": "bleeding_location", "value": "bras", "status": "KNOWN"}
    ]
    record = container.sessions.get(UUID(session_id))
    assert record.awaiting_clarification is False


def test_short_answer_inherits_conversation_language(
    build_client, fake_ollama_factory
):
    clarification = make_classification_payload(
        category="UNKNOWN",
        language="FR",
        confidence=0.1,
        observations=[],
        uncertainty=True,
        clarification_required=True,
    )
    neutral_answer = make_classification_payload(
        category="BURN",
        language="UNKNOWN",
        confidence=0.9,
        observations=[
            {"field": "burn_location", "value": "bras", "status": "KNOWN"}
        ],
    )
    fake = fake_ollama_factory(
        response=[json.dumps(clarification), json.dumps(neutral_answer)]
    )
    client, _ = build_client(ollama=fake)
    session_id = _new_session(client, "FR")

    assert _send(client, session_id, "Quelqu'un ne va pas bien.").status_code == 200
    second = _send(client, session_id, "bras")
    assert second.status_code == 200
    body = second.json()
    assert body["language"] == "FR"
    assert body["classification"]["language"] == "FR"
    assert body["source_type"] == "RETRIEVED_DEMO"
    assert body["document"]["document_id"] == "DEMO-010"


def test_unknown_observation_never_overwrites_explicit_known_fact(
    build_client, fake_ollama_factory
):
    first_payload = make_classification_payload(
        category="EXTERNAL_BLEEDING",
        language="FR",
        confidence=0.95,
        observations=[
            {
                "field": "reported_symptom",
                "value": "saignement au bras",
                "status": "KNOWN",
            },
            {"field": "bleeding_location", "value": "bras", "status": "KNOWN"},
        ],
    )
    second_payload = make_classification_payload(
        category="EXTERNAL_BLEEDING",
        language="FR",
        confidence=0.95,
        observations=[
            {
                "field": "bleeding_location",
                "value": "non renseigné",
                "status": "UNKNOWN",
            },
            {
                "field": "consciousness_status",
                "value": "consciente",
                "status": "KNOWN",
            },
        ],
    )
    fake = fake_ollama_factory(
        response=[json.dumps(first_payload), json.dumps(second_payload)]
    )
    client, _ = build_client(ollama=fake)
    session_id = _new_session(client, "FR")

    assert _send(client, session_id, "Une personne saigne au bras.").status_code == 200
    assert _send(client, session_id, "Elle est consciente.").status_code == 200

    summary = client.get(f"/sessions/{session_id}/summary").json()
    observations = {
        item["field"]: item for item in summary["observations"]
    }
    assert observations["reported_symptom"]["value"] == "saignement au bras"
    assert observations["bleeding_location"]["value"] == "bras"
    assert observations["consciousness_status"]["value"] == "consciente"
    assert all(item["status"] == "KNOWN" for item in summary["observations"])
    assert "non renseigné" not in {
        item["value"] for item in summary["observations"]
    }


def test_merge_explicit_observations_ignores_unknown_entries():
    prior = Observation(
        field="bleeding_location", value="bras", status=ObservationStatus.KNOWN
    )
    unknown = Observation(
        field="bleeding_location",
        value="non renseigné",
        status=ObservationStatus.UNKNOWN,
    )
    new = Observation(
        field="consciousness_status",
        value="consciente",
        status=ObservationStatus.KNOWN,
    )
    merged = merge_explicit_observations([prior], [unknown, new])
    assert {(item.field.value, item.value) for item in merged} == {
        ("bleeding_location", "bras"),
        ("consciousness_status", "consciente"),
    }


def test_repeated_ambiguous_answers_add_no_observation(
    build_client, fake_ollama_factory
):
    ambiguous = make_classification_payload(
        category="UNKNOWN",
        language="FR",
        confidence=0.1,
        observations=[],
        uncertainty=True,
        clarification_required=True,
    )
    fake = fake_ollama_factory(
        response=[json.dumps(ambiguous), json.dumps(ambiguous)]
    )
    client, container = build_client(ollama=fake)
    session_id = _new_session(client)

    first = _send(client, session_id, "Quelqu'un ne va pas bien.")
    second = _send(client, session_id, "Je ne sais pas.")
    assert first.json()["source_type"] == "CLARIFICATION"
    assert second.status_code == 200
    body = second.json()
    assert body["source_type"] == "CLARIFICATION"
    assert body["fallback_reason"] == "UNKNOWN_CATEGORY"
    assert body["document"] is None
    assert body["classification"]["observations"] == []
    assert "S3_SELECTION" not in body["states_visited"]

    summary = client.get(f"/sessions/{session_id}/summary").json()
    assert summary["message_count"] == 2
    assert summary["observations"] == []
    assert container.sessions.get(UUID(session_id)).awaiting_clarification is True


def test_follow_up_fallback_preserves_facts_without_inventing(
    build_client, fake_ollama_factory
):
    known_turn = make_classification_payload(
        category="EXTERNAL_BLEEDING",
        language="FR",
        confidence=0.95,
        observations=[
            {"field": "bleeding_location", "value": "bras", "status": "KNOWN"}
        ],
    )

    def respond(call: int):
        if call == 1:
            return json.dumps(known_turn)
        return OllamaUnavailableError("connection refused")

    fake = fake_ollama_factory(response=respond)
    client, _ = build_client(ollama=fake)
    session_id = _new_session(client)

    first = _send(client, session_id, "Une personne saigne au bras.")
    assert first.json()["source_type"] == "RETRIEVED_DEMO"
    second = _send(client, session_id, "Il respire.")
    assert second.status_code == 200
    body = second.json()
    assert body["source_type"] == "FALLBACK"
    assert body["fallback_reason"] == "OLLAMA_UNAVAILABLE"
    assert body["classification_source"] == "HEURISTIC_FALLBACK"
    assert body["classification"]["category"] == "UNKNOWN"
    assert body["classification"]["observations"] == []
    assert body["document"] is None

    summary = client.get(f"/sessions/{session_id}/summary").json()
    assert summary["observations"] == [
        {"field": "bleeding_location", "value": "bras", "status": "KNOWN"}
    ]


def test_user_prompt_lists_only_explicit_known_observations():
    known = Observation(
        field="bleeding_location", value="bras", status=ObservationStatus.KNOWN
    )
    unknown = Observation(
        field="patient_age_group", value="inconnu", status=ObservationStatus.UNKNOWN
    )
    context = ConversationContext(
        prior_observations=(known, unknown),
        prior_category=EmergencyCategory.EXTERNAL_BLEEDING,
        prior_language=LanguageCode.FR,
        awaiting_clarification=True,
        turn_index=2,
    )
    prompt = build_user_prompt("bras", LanguageCode.FR, context)
    assert '"bleeding_location"' in prompt
    assert '"value": "bras"' in prompt
    assert "patient_age_group" not in prompt
    assert '"awaiting_clarification": true' in prompt
    assert "never invent facts" in prompt.lower()


def test_sequential_executor_keeps_multi_turn_context(
    build_client, fake_ollama_factory, monkeypatch
):
    monkeypatch.setattr(workflow_module, "LANGGRAPH_AVAILABLE", False)
    clarification = make_classification_payload(
        category="UNKNOWN",
        language="FR",
        confidence=0.1,
        observations=[],
        uncertainty=True,
        clarification_required=True,
    )
    resolved = make_classification_payload(
        category="EXTERNAL_BLEEDING",
        language="FR",
        confidence=0.94,
        observations=[
            {"field": "bleeding_location", "value": "bras", "status": "KNOWN"}
        ],
    )
    fake = fake_ollama_factory(
        response=[json.dumps(clarification), json.dumps(resolved)]
    )
    client, container = build_client(ollama=fake)
    assert container.workflow._graph is None
    session_id = _new_session(client)

    assert _send(client, session_id, "Quelqu'un ne va pas bien.").json()[
        "source_type"
    ] == "CLARIFICATION"
    second = _send(client, session_id, "bras")
    assert second.status_code == 200
    assert second.json()["source_type"] == "RETRIEVED_DEMO"
    assert second.json()["document"]["document_id"] == "DEMO-007"
