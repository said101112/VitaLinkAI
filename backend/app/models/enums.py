"""Closed enumerations shared by the API and the deterministic workflow."""

from __future__ import annotations

from enum import Enum


class EmergencyCategory(str, Enum):
    CARDIAC_ARREST = "CARDIAC_ARREST"
    CHOKING = "CHOKING"
    EXTERNAL_BLEEDING = "EXTERNAL_BLEEDING"
    BURN = "BURN"
    UNCONSCIOUSNESS = "UNCONSCIOUSNESS"
    STROKE = "STROKE"
    SEIZURE = "SEIZURE"
    FRACTURE = "FRACTURE"
    POISONING = "POISONING"
    CHEST_PAIN = "CHEST_PAIN"
    UNKNOWN = "UNKNOWN"


class LanguageCode(str, Enum):
    FR = "FR"
    AR = "AR"
    DARIJA = "DARIJA"
    EN = "EN"
    UNKNOWN = "UNKNOWN"


class ObservationStatus(str, Enum):
    KNOWN = "KNOWN"
    UNKNOWN = "UNKNOWN"


class ObservationField(str, Enum):
    REPORTED_SYMPTOM = "reported_symptom"
    BLEEDING_LOCATION = "bleeding_location"
    BURN_LOCATION = "burn_location"
    BREATHING_STATUS = "breathing_status"
    CONSCIOUSNESS_STATUS = "consciousness_status"
    SPEECH_STATUS = "speech_status"
    CHEST_PAIN = "chest_pain"
    INJURY_MECHANISM = "injury_mechanism"
    PATIENT_AGE_GROUP = "patient_age_group"
    TIME_SINCE_ONSET = "time_since_onset"
    OTHER_EXPLICIT_FACT = "other_explicit_fact"


class SessionState(str, Enum):
    S0_WELCOME = "S0_WELCOME"
    S1_INTERPRETATION = "S1_INTERPRETATION"
    S2_VALIDATION = "S2_VALIDATION"
    S3_SELECTION = "S3_SELECTION"
    S4_RESPONSE = "S4_RESPONSE"
    S5_END = "S5_END"


class DocumentStatus(str, Enum):
    APPROVED_DEMO = "APPROVED_DEMO"
    DRAFT = "DRAFT"
    REJECTED = "REJECTED"


class ClassificationSource(str, Enum):
    CONTROL = "CONTROL"
    LLM = "LLM"
    HEURISTIC_FALLBACK = "HEURISTIC_FALLBACK"
    SECURITY_OVERRIDE = "SECURITY_OVERRIDE"


class ResponseSource(str, Enum):
    RETRIEVED_DEMO = "RETRIEVED_DEMO"
    CLARIFICATION = "CLARIFICATION"
    FALLBACK = "FALLBACK"


class FallbackReason(str, Enum):
    OLLAMA_UNAVAILABLE = "OLLAMA_UNAVAILABLE"
    MODEL_OUTPUT_INVALID = "MODEL_OUTPUT_INVALID"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    AMBIGUOUS_INPUT = "AMBIGUOUS_INPUT"
    UNKNOWN_CATEGORY = "UNKNOWN_CATEGORY"
    UNSUPPORTED_LANGUAGE = "UNSUPPORTED_LANGUAGE"
    NO_APPROVED_DOCUMENT = "NO_APPROVED_DOCUMENT"
    QDRANT_UNAVAILABLE = "QDRANT_UNAVAILABLE"
    PROMPT_INJECTION_SUSPECTED = "PROMPT_INJECTION_SUSPECTED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class WorkflowDecision(str, Enum):
    RETRIEVE = "RETRIEVE"
    CLARIFY = "CLARIFY"
    FALLBACK = "FALLBACK"
