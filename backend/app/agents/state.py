"""Workflow state and result types."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TypedDict
from uuid import UUID

from app.models.enums import (
    ClassificationSource,
    EmergencyCategory,
    FallbackReason,
    LanguageCode,
    ObservationField,
    ObservationStatus,
    ResponseSource,
    SessionState,
    WorkflowDecision,
)
from app.models.schemas import CorpusDocument, NLPClassification, Observation


def merge_explicit_observations(
    *groups: Iterable[Observation],
) -> list[Observation]:
    """Merge explicit KNOWN facts without inventing or downgrading observations."""
    merged: dict[ObservationField, Observation] = {}
    for group in groups:
        for observation in group:
            if observation.status is ObservationStatus.KNOWN:
                merged[observation.field] = observation
    return list(merged.values())


class WorkflowState(TypedDict, total=False):
    protocol_id: str | None
    step_number: int | None
    step_count: int | None
    session_id: UUID
    message: str
    preferred_language: LanguageCode | None
    prior_observations: list[Observation]
    prior_category: EmergencyCategory | None
    prior_retrieved_category: EmergencyCategory | None
    prior_language: LanguageCode | None
    awaiting_clarification: bool
    turn_index: int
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
    observations: list[Observation] = field(default_factory=list)
    fallback_reason: FallbackReason | None = None
    heuristic_hint: str | None = None
    injection_suspected: bool = False
    step_number: int | None = None
    step_count: int | None = None
    document: CorpusDocument | None = None
    retrieval_score: float | None = None
