"""Strict Pydantic v2 schemas for NLP output, API payloads and corpus documents."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models.enums import (
    ClassificationSource,
    DocumentStatus,
    EmergencyCategory,
    FallbackReason,
    LanguageCode,
    ObservationField,
    ObservationStatus,
    ResponseSource,
    SessionState,
)

MAX_MESSAGE_LENGTH = 2000
MAX_OBSERVATIONS = 8
MAX_OBSERVATION_VALUE_LENGTH = 300
MAX_DOCUMENT_CONTENT_LENGTH = 4000

_EMPTY_OBSERVATION_VALUES = {
    "",
    "unknown",
    "unknown.",
    "not stated",
    "not stated by user",
    "n/a",
    "none",
    "non renseigné",
    "non renseigne",
    "غير معروف",
    "ma3loumach",
}


class Observation(BaseModel):
    """One explicitly stated fact extracted from the user's message."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    field: ObservationField
    value: str = Field(min_length=1, max_length=MAX_OBSERVATION_VALUE_LENGTH)
    status: ObservationStatus

    @model_validator(mode="after")
    def _known_values_cannot_be_empty_placeholders(self) -> "Observation":
        if (
            self.status is ObservationStatus.KNOWN
            and self.value.strip().lower() in _EMPTY_OBSERVATION_VALUES
        ):
            raise ValueError(
                "A KNOWN observation must contain an explicitly stated value; "
                "use status=UNKNOWN instead."
            )
        return self


class NLPClassification(BaseModel):
    """Strict schema for the JSON returned by the local language model."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: EmergencyCategory
    language: LanguageCode
    confidence: float = Field(ge=0.0, le=1.0)
    observations: list[Observation] = Field(
        default_factory=list, max_length=MAX_OBSERVATIONS
    )
    uncertainty: bool
    clarification_required: bool

    @model_validator(mode="after")
    def _unknown_category_is_always_uncertain(self) -> "NLPClassification":
        if self.category is EmergencyCategory.UNKNOWN and not self.uncertainty:
            raise ValueError("Category UNKNOWN must be flagged with uncertainty=true")
        return self


class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    preferred_language: LanguageCode | None = None

    @field_validator("content")
    @classmethod
    def _validate_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message content must not be blank")
        if "\x00" in cleaned:
            raise ValueError("Message content must not contain NUL characters")
        return cleaned


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_language: LanguageCode | None = None


class SessionResponse(BaseModel):
    session_id: UUID
    language: LanguageCode
    current_state: SessionState
    created_at: datetime
    expires_at: datetime


class SessionSummaryResponse(BaseModel):
    session_id: UUID
    language: LanguageCode
    current_state: SessionState
    created_at: datetime
    expires_at: datetime
    message_count: int
    last_category: EmergencyCategory | None = None
    last_language: LanguageCode | None = None
    observations: list[Observation] = Field(default_factory=list)


class CorpusDocument(BaseModel):
    """Demonstration document stored in Qdrant."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    document_id: str = Field(pattern=r"^DEMO-\d{3,6}$")
    scenario: EmergencyCategory
    language: LanguageCode
    version: str = Field(pattern=r"^\d+\.\d+(\.\d+)?$")
    status: DocumentStatus
    source: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=MAX_DOCUMENT_CONTENT_LENGTH)
    approved_at: datetime | None = None


class MessageResponse(BaseModel):
    session_id: UUID
    state: SessionState
    language: LanguageCode
    classification: NLPClassification
    classification_source: ClassificationSource
    confidence: float = Field(ge=0.0, le=1.0)
    uncertainty: bool
    clarification_required: bool
    source_type: ResponseSource
    assistant_message: str
    requires_answer: bool = False
    step_number: int | None = None
    step_count: int | None = None
    document: CorpusDocument | None = None
    retrieval_score: float | None = None
    fallback_reason: FallbackReason | None = None
    heuristic_hint: str | None = None
    prompt_injection_suspected: bool = False
    disclaimer: str
    states_visited: list[SessionState]
    timestamp: datetime
    session_expires_at: datetime


class RetrievalSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: EmergencyCategory
    language: LanguageCode
    query: str | None = Field(default=None, max_length=500)
    version: str | None = Field(default=None, pattern=r"^\d+\.\d+(\.\d+)?$")
    limit: int | None = Field(default=None, ge=1, le=10)

    @field_validator("query")
    @classmethod
    def _clean_query(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class RetrievalResult(BaseModel):
    document: CorpusDocument
    score: float


class RetrievalSearchResponse(BaseModel):
    scenario: EmergencyCategory
    language: LanguageCode
    version: str
    status: DocumentStatus = DocumentStatus.APPROVED_DEMO
    count: int
    results: list[RetrievalResult]


class CorpusListResponse(BaseModel):
    count: int
    documents: list[CorpusDocument]


class HealthResponse(BaseModel):
    status: str = Field(pattern=r"^(healthy|degraded)$")
    version: str
    environment: str
    services: dict[str, str]
    ollama_model: str
    collection: str
    timestamp: datetime
