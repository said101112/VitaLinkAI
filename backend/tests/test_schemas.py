"""Tests 3-5: strict Pydantic schemas for NLP output and API input."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models.enums import EmergencyCategory, LanguageCode, ObservationStatus
from app.models.schemas import MessageRequest, NLPClassification, Observation


def _valid_payload() -> dict:
    return {
        "category": "EXTERNAL_BLEEDING",
        "language": "FR",
        "confidence": 0.92,
        "observations": [
            {
                "field": "reported_symptom",
                "value": "The user reports visible bleeding",
                "status": "KNOWN",
            }
        ],
        "uncertainty": False,
        "clarification_required": False,
    }


def test_valid_classification_is_accepted():
    classification = NLPClassification.model_validate(_valid_payload())
    assert classification.category is EmergencyCategory.EXTERNAL_BLEEDING
    assert classification.language is LanguageCode.FR
    assert classification.confidence == 0.92
    assert classification.observations[0].status is ObservationStatus.KNOWN


@pytest.mark.parametrize(
    "category",
    ["HEART_ATTACK", "first_aid", "", "EXTERNAL_BLEEDING "],
)
def test_invalid_category_is_rejected(category):
    payload = _valid_payload()
    payload["category"] = category
    with pytest.raises(ValidationError):
        NLPClassification.model_validate(payload)


@pytest.mark.parametrize("confidence", [-0.01, 1.01, 42, "high"])
def test_invalid_confidence_is_rejected(confidence):
    payload = _valid_payload()
    payload["confidence"] = confidence
    with pytest.raises(ValidationError):
        NLPClassification.model_validate(payload)


def test_extra_model_keys_are_rejected():
    payload = _valid_payload()
    payload["medical_advice"] = "Give aspirin"
    with pytest.raises(ValidationError):
        NLPClassification.model_validate(payload)


def test_unknown_category_requires_uncertainty():
    payload = _valid_payload()
    payload.update({"category": "UNKNOWN", "uncertainty": False, "observations": []})
    with pytest.raises(ValidationError):
        NLPClassification.model_validate(payload)


def test_invalid_observation_field_is_rejected():
    payload = _valid_payload()
    payload["observations"][0]["field"] = "diagnosis"
    with pytest.raises(ValidationError):
        NLPClassification.model_validate(payload)


def test_known_observation_cannot_have_unknown_value():
    with pytest.raises(ValidationError):
        Observation(
            field="reported_symptom",
            value="unknown",
            status=ObservationStatus.KNOWN,
        )


def test_observation_status_is_required():
    payload = _valid_payload()
    del payload["observations"][0]["status"]
    with pytest.raises(ValidationError):
        NLPClassification.model_validate(payload)


def test_message_request_rejects_blank_content():
    with pytest.raises(ValidationError):
        MessageRequest(content="    ")


def test_message_request_rejects_too_long_content():
    with pytest.raises(ValidationError):
        MessageRequest(content="a" * 2001)


def test_message_request_strips_whitespace():
    request = MessageRequest(content="  Une personne saigne.  ")
    assert request.content == "Une personne saigne."


def test_message_request_rejects_extra_fields():
    with pytest.raises(ValidationError):
        MessageRequest(content="Bonjour", execute="rm -rf /")
