"""Workflow state and result types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypedDict
from uuid import UUID

from app.models.enums import (
    ClassificationSource,
    FallbackReason,
    LanguageCode,
    ResponseSource,
    SessionState,
    WorkflowDecision,
)
from app.models.schemas import CorpusDocument, NLPClassification


class WorkflowState(TypedDict, total=False):
    session_id: UUID
    message: str
    preferred_language: LanguageCode | None
    classification: NLPClassification | None
    classification_source: ClassificationSource
    fallback_reason: FallbackReason | None
    heuristic_hint: str | None
    injection_suspected: bool
    decision: WorkflowDecision
    document: CorpusDocument | None
    retrieval_score: float | None
    source_type: ResponseSource
    assistant_message: str
    states_visited: list[SessionState]


@dataclass
class WorkflowResult:
    classification: NLPClassification
    classification_source: ClassificationSource
    source_type: ResponseSource
    assistant_message: str
    states_visited: list[SessionState]
    fallback_reason: FallbackReason | None = None
    heuristic_hint: str | None = None
    injection_suspected: bool = False
    document: CorpusDocument | None = None
    retrieval_score: float | None = None
