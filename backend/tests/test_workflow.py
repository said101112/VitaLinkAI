"""Explicit deterministic workflow transition tests."""

from __future__ import annotations

import asyncio
import json
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient

from app.agents import workflow as workflow_module
from app.agents.workflow import EmergencyWorkflow
from app.core.security import detect_language_heuristic
from app.models.enums import (
    ClassificationSource,
    EmergencyCategory,
    FallbackReason,
    LanguageCode,
    ResponseSource,
    SessionState,
    WorkflowDecision,
)
from app.models.schemas import NLPClassification
from app.services.corpus_service import CorpusService
from app.services.embedding_service import EmbeddingService
from app.services.nlp_service import NLPService
from app.services.qdrant_service import QdrantService
from app.services.session_service import SessionService

from conftest import BrokenQdrantClient, make_classification_payload


def _build_workflow(
    settings,
    fake,
    *,
    seed: bool = True,
    qdrant: QdrantService | None = None,
    sessions: SessionService | None = None,
    prepare_collection: bool = True,
):
    embeddings = EmbeddingService(settings)
    active_qdrant = qdrant or QdrantService(
        settings, client=QdrantClient(":memory:")
    )
    corpus = CorpusService(settings)
    if seed:
        load_result = corpus.load_documents()
        corpus.ingest(load_result.documents, embeddings, active_qdrant)
    elif prepare_collection:
        active_qdrant.ensure_collection(embeddings.dimension)
    active_sessions = sessions or SessionService(ttl_seconds=3600, max_messages=100)
    workflow = EmergencyWorkflow(
        settings=settings,
        sessions=active_sessions,
        nlp=NLPService(fake, settings),
        embeddings=embeddings,
        qdrant=active_qdrant,
    )
    return workflow, active_sessions


def _classification(**overrides) -> NLPClassification:
    payload = make_classification_payload(**overrides)
    return NLPClassification.model_validate(payload)


def _validate(workflow: EmergencyWorkflow, **state_overrides):
    state = {
        "classification": _classification(),
        "classification_source": ClassificationSource.LLM,
        "fallback_reason": None,
        "states_visited": [],
        "message": "",
        "session_id": uuid4(),
        "preferred_language": None,
    }
    state.update(state_overrides)
    return asyncio.run(workflow._validate_node(state))


@pytest.mark.parametrize(
    ("classification_kwargs", "source", "reason", "expected_decision", "expected_reason"),
    [
        (
            {},
            ClassificationSource.LLM,
            None,
            WorkflowDecision.RETRIEVE,
            None,
        ),
        (
            {"category": "UNKNOWN", "confidence": 0.1, "uncertainty": True,
             "clarification_required": True},
            ClassificationSource.LLM,
            None,
            WorkflowDecision.CLARIFY,
            FallbackReason.UNKNOWN_CATEGORY,
        ),
        (
            {"category": "CHOKING", "confidence": 0.9, "uncertainty": True},
            ClassificationSource.LLM,
            None,
            WorkflowDecision.CLARIFY,
            FallbackReason.AMBIGUOUS_INPUT,
        ),
        (
            {"category": "CHOKING", "confidence": 0.3},
            ClassificationSource.LLM,
            None,
            WorkflowDecision.CLARIFY,
            FallbackReason.LOW_CONFIDENCE,
        ),
        (
            {"category": "CHOKING", "language": "UNKNOWN", "confidence": 0.9},
            ClassificationSource.LLM,
            None,
            WorkflowDecision.CLARIFY,
            FallbackReason.UNSUPPORTED_LANGUAGE,
        ),
        (
            {"category": "UNKNOWN", "confidence": 0.0, "uncertainty": True,
             "clarification_required": True},
            ClassificationSource.HEURISTIC_FALLBACK,
            FallbackReason.OLLAMA_UNAVAILABLE,
            WorkflowDecision.FALLBACK,
            FallbackReason.OLLAMA_UNAVAILABLE,
        ),
        (
            {"category": "UNKNOWN", "confidence": 0.0, "uncertainty": True,
             "clarification_required": True},
            ClassificationSource.SECURITY_OVERRIDE,
            FallbackReason.PROMPT_INJECTION_SUSPECTED,
            WorkflowDecision.FALLBACK,
            FallbackReason.PROMPT_INJECTION_SUSPECTED,
        ),
    ],
)
def test_validation_transition_table(
    make_settings,
    fake_ollama_factory,
    classification_kwargs,
    source,
    reason,
    expected_decision,
    expected_reason,
):
    settings = make_settings()
    workflow, _ = _build_workflow(settings, fake_ollama_factory(), seed=False)
    state = _validate(
        workflow,
        classification=_classification(**classification_kwargs),
        classification_source=source,
        fallback_reason=reason,
    )
    assert state["decision"] is expected_decision
    assert state["fallback_reason"] is expected_reason
    assert SessionState.S2_VALIDATION in state["states_visited"]


@pytest.mark.skipif(
    not workflow_module.LANGGRAPH_AVAILABLE, reason="langgraph not installed"
)
def test_langgraph_valid_path_visits_all_states(
    make_settings, fake_ollama_factory
):
    settings = make_settings()
    workflow, sessions = _build_workflow(settings, fake_ollama_factory())
    session = sessions.create(LanguageCode.FR)
    sessions.start_turn(session.session_id)

    result = asyncio.run(
        workflow.process(
            session,
            "Une personne saigne beaucoup au niveau du bras.",
            LanguageCode.FR,
        )
    )
    assert result.source_type is ResponseSource.RETRIEVED_DEMO
    assert result.document is not None
    assert result.document.scenario is EmergencyCategory.EXTERNAL_BLEEDING
    assert result.states_visited == [
        SessionState.S1_INTERPRETATION,
        SessionState.S2_VALIDATION,
        SessionState.S3_SELECTION,
        SessionState.S4_RESPONSE,
        SessionState.S5_END,
    ]


def test_ambiguous_input_skips_selection(make_settings, fake_ollama_factory):
    settings = make_settings()
    fake = fake_ollama_factory(
        response=json.dumps(
            make_classification_payload(
                category="CHOKING",
                confidence=0.9,
                uncertainty=True,
                clarification_required=True,
            )
        )
    )
    workflow, sessions = _build_workflow(settings, fake)
    session = sessions.create(LanguageCode.FR)
    sessions.start_turn(session.session_id)

    result = asyncio.run(
        workflow.process(session, "Quelqu'un ne va pas bien.", LanguageCode.FR)
    )
    assert result.source_type is ResponseSource.CLARIFICATION
    assert result.fallback_reason is FallbackReason.AMBIGUOUS_INPUT
    assert result.document is None
    assert result.states_visited == [
        SessionState.S1_INTERPRETATION,
        SessionState.S2_VALIDATION,
        SessionState.S4_RESPONSE,
        SessionState.S5_END,
    ]


def test_no_document_falls_back_after_selection(
    make_settings, fake_ollama_factory
):
    settings = make_settings()
    fake = fake_ollama_factory(
        response=json.dumps(
            make_classification_payload(category="BURN", language="FR")
        )
    )
    workflow, sessions = _build_workflow(settings, fake, seed=False)
    session = sessions.create(LanguageCode.FR)
    sessions.start_turn(session.session_id)

    result = asyncio.run(workflow.process(session, "Brûlure au bras.", LanguageCode.FR))
    assert result.source_type is ResponseSource.FALLBACK
    assert result.fallback_reason is FallbackReason.NO_APPROVED_DOCUMENT
    assert result.document is None
    assert SessionState.S3_SELECTION in result.states_visited
    assert result.states_visited[-1] is SessionState.S5_END


def test_qdrant_failure_falls_back_after_selection(
    make_settings, fake_ollama_factory
):
    settings = make_settings()
    broken = QdrantService(settings, client=BrokenQdrantClient())
    workflow, sessions = _build_workflow(
        settings,
        fake_ollama_factory(),
        qdrant=broken,
        seed=False,
        prepare_collection=False,
    )
    session = sessions.create(LanguageCode.FR)
    sessions.start_turn(session.session_id)

    result = asyncio.run(
        workflow.process(session, "Une personne saigne au bras.", LanguageCode.FR)
    )
    assert result.source_type is ResponseSource.FALLBACK
    assert result.fallback_reason is FallbackReason.QDRANT_UNAVAILABLE
    assert SessionState.S3_SELECTION in result.states_visited
    assert result.document is None


def test_sequential_executor_matches_graph_behaviour(
    make_settings, fake_ollama_factory, monkeypatch
):
    monkeypatch.setattr(workflow_module, "LANGGRAPH_AVAILABLE", False)
    settings = make_settings()
    workflow, sessions = _build_workflow(settings, fake_ollama_factory())
    assert workflow._graph is None
    session = sessions.create(LanguageCode.FR)
    sessions.start_turn(session.session_id)

    result = asyncio.run(
        workflow.process(
            session,
            "Une personne saigne beaucoup au niveau du bras.",
            LanguageCode.FR,
        )
    )
    assert result.source_type is ResponseSource.RETRIEVED_DEMO
    assert result.states_visited == [
        SessionState.S1_INTERPRETATION,
        SessionState.S2_VALIDATION,
        SessionState.S3_SELECTION,
        SessionState.S4_RESPONSE,
        SessionState.S5_END,
    ]


def test_workflow_saves_factual_observations(
    make_settings, fake_ollama_factory
):
    settings = make_settings()
    workflow, sessions = _build_workflow(settings, fake_ollama_factory())
    session = sessions.create(LanguageCode.FR)
    sessions.start_turn(session.session_id)

    asyncio.run(
        workflow.process(session, "Une personne saigne au bras.", LanguageCode.FR)
    )
    summary = sessions.summary(session.session_id)
    assert summary.message_count == 1
    assert summary.last_category is EmergencyCategory.EXTERNAL_BLEEDING
    assert summary.observations
