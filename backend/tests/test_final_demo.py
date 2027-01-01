import json
from pathlib import Path

import pytest

from app.models.enums import EmergencyCategory, LanguageCode
from app.services.tts_service import build_allowlist, normalize_text
from conftest import make_classification_payload

CASES = json.loads((Path(__file__).resolve().parents[2] / "scripts" / "final_demo_cases.json").read_text(encoding="utf-8"))


def test_final_case_matrix_is_complete():
    expected = {(s.value, l.value) for s in EmergencyCategory if s.value != "UNKNOWN"
                for l in LanguageCode if l.value != "UNKNOWN"}
    assert len(CASES) == 30
    assert {(c["scenario"], c["language"]) for c in CASES} == expected


@pytest.mark.parametrize("case", CASES, ids=lambda c: f'{c["scenario"]}-{c["language"]}')
def test_release_card_and_tts_permissions(case, build_client, fake_ollama_factory):
    fake = fake_ollama_factory(response=json.dumps(make_classification_payload(
        category=case["scenario"], language=case["language"])))
    client, container = build_client(ollama=fake)
    created = client.post("/sessions", json={"preferred_language":case["language"]})
    sid = created.json()["session_id"]
    response = client.post(f"/sessions/{sid}/messages", json={"content":case["cases"][0][1]})
    assert response.status_code == 200
    body = response.json()
    assert body["source_type"] == "RETRIEVED_DEMO"
    doc = body["document"]
    assert doc["version"] == "2.0"
    assert doc["scenario"] == case["scenario"]
    assert doc["language"] == case["language"]
    assert doc["status"] == "APPROVED_DEMO"
    assert doc["approved_at"] is None
    assert doc["source"].startswith("https://www.redcross.org.uk/")
    assert doc["content"] in body["assistant_message"]
    allowed = build_allowlist(container._approved_document_contents())
    assert normalize_text(body["assistant_message"]) in allowed
    assert normalize_text("invent arbitrary treatment") not in allowed


def test_followup_collects_missing_fact_instead_of_repeating_card(build_client, fake_ollama_factory):
    responses = [
        json.dumps(make_classification_payload(observations=[
            {"field": "reported_symptom", "value": "saignement au bras", "status": "KNOWN"},
        ])),
        json.dumps(make_classification_payload(observations=[
            {"field": "consciousness_status", "value": "répond à la voix", "status": "KNOWN"},
        ])),
    ]
    client, container = build_client(ollama=fake_ollama_factory(response=responses))
    sid = client.post("/sessions", json={"preferred_language": "FR"}).json()["session_id"]
    first = client.post(f"/sessions/{sid}/messages", json={"content":"Il saigne du bras."}).json()
    assert first["document"]["content"] in first["assistant_message"]
    second = client.post(f"/sessions/{sid}/messages", json={"content":"Oui il répond à la voix."}).json()
    assert second["source_type"] == "RETRIEVED_DEMO"
    assert "respire-t-elle normalement" in second["assistant_message"]
    assert normalize_text(second["assistant_message"]) in build_allowlist(container._approved_document_contents())
    facts = client.get(f"/sessions/{sid}/summary").json()["observations"]
    assert {fact["field"] for fact in facts} >= {"reported_symptom", "consciousness_status"}
