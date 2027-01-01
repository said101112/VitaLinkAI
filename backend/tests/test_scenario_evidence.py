"""Independent vocabulary and classifier disagreement tests (not live-model accuracy)."""
import asyncio
import json

import pytest

from app.core.scenario_evidence import unique_scenario_hint
from app.models.enums import EmergencyCategory, ResponseSource
from app.services.nlp_service import NLPService, build_user_prompt
from conftest import make_classification_payload


@pytest.mark.parametrize("message, expected", [
    ("T7req mskin f rjlo.", "BURN"),
    ("Mra ma kayjawbch walakin kaytnaffes 3adi.", "UNCONSCIOUSNESS"),
    ("Ma kayjawebch o ma kaytnefesch.", "CARDIAC_ARREST"),
    ("Faj2a yedha d3fat o lhadra tqila.", "STROKE"),
    ("Kan kaytchennj men chwiya.", "SEIZURE"),
    ("Ta7 o rjlo m3awja.", "FRACTURE"),
    ("Chrab javel b ghalat.", "POISONING"),
    ("Kayn wje3 f ssder.", "CHEST_PAIN"),
    ("أصيبت بحروق بسبب الحرارة.", "BURN"),
    ("لا يستجيب ولا يتنفس.", "CARDIAC_ARREST"),
    ("مريض فاقد للوعي ويتنفس.", "UNCONSCIOUSNESS"),
    ("سقطت الفتاة والساق مشوهة.", "FRACTURE"),
    ("يعاني الرجل من ألم في الصدر.", "CHEST_PAIN"),
    ("Il a brusquement une faiblesse du bras et parle difficilement.", "STROKE"),
    ("Elle ressent une forte douleur thoracique.", "CHEST_PAIN"),
    ("Elle a une brûlure et saigne énormément.", None),
    ("Il n'y a pas de brûlure.", None),
    ("Je ne sais pas si elle a une fracture.", None),
    ("Bonjour, je ne comprends pas.", None),
])
def test_conservative_vocabulary_hints(message, expected):
    result = unique_scenario_hint(message)
    assert (result.value if result else None) == expected


def test_initial_hint_is_a_candidate_not_a_decision():
    prompt = build_user_prompt("T7req f rjlo.", None)
    assert "BURN is a plausible scenario" in prompt
    assert "choose UNKNOWN if uncertain" in prompt


def test_disagreement_retry_accepts_corrected_model(make_settings, fake_ollama_factory):
    fake = fake_ollama_factory(response=[
        json.dumps(make_classification_payload(category="EXTERNAL_BLEEDING", language="DARIJA")),
        json.dumps(make_classification_payload(category="BURN", language="DARIJA")),
    ])
    outcome = asyncio.run(NLPService(fake, make_settings()).classify("Wa7da t7req f rjleha."))
    assert fake.calls == 2
    assert "previous classification selected EXTERNAL_BLEEDING" in fake.user_prompt
    assert outcome.classification.category is EmergencyCategory.BURN


def test_persistent_disagreement_never_retrieves_wrong_card(build_client, fake_ollama_factory):
    fake = fake_ollama_factory(response=json.dumps(make_classification_payload(category="STROKE")))
    client, _ = build_client(ollama=fake)
    sid = client.post("/sessions").json()["session_id"]
    body = client.post(f"/sessions/{sid}/messages", json={"content": "Douleur dans la poitrine."}).json()
    assert fake.calls == 2
    assert body["source_type"] == ResponseSource.CLARIFICATION.value
    assert body["classification"]["category"] == EmergencyCategory.UNKNOWN.value
    assert body["document"] is None
