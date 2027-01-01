"""Deterministic emergency-processing workflow.

Logical states:
S0 WELCOME -> S1 INTERPRETATION -> S2 VALIDATION -> S3 SELECTION
-> S4 RESPONSE -> S5 END

The LLM only produces a validated classification. Every transition and every
retrieval filter is implemented here in deterministic Python code.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.agents.state import (
    WorkflowResult,
    WorkflowState,
    merge_explicit_observations,
)
from app.config import Settings
from app.core import guidance, messages
from app.core.privacy import redact
from app.models.enums import (
    ClassificationSource,
    EmergencyCategory,
    FallbackReason,
    LanguageCode,
    ObservationField,
    ResponseSource,
    SessionState,
    WorkflowDecision,
)
from app.models.schemas import NLPClassification
from app.services.embedding_service import EmbeddingService
from app.services.nlp_service import ConversationContext, NLPService
from app.services.qdrant_service import QdrantService
from app.services.session_service import SessionRecord, SessionService

logger = logging.getLogger(__name__)

try:  # pragma: no cover - exercised through the LangGraph path when installed
    from langgraph.graph import END, START, StateGraph

    LANGGRAPH_AVAILABLE = True
except Exception:  # pragma: no cover - sequential fallback
    LANGGRAPH_AVAILABLE = False
    END = START = StateGraph = None  # type: ignore[assignment]


class EmergencyWorkflow:
    def __init__(
        self,
        settings: Settings,
        sessions: SessionService,
        nlp: NLPService,
        embeddings: EmbeddingService,
        qdrant: QdrantService,
    ) -> None:
        self._settings = settings
        self._sessions = sessions
        self._nlp = nlp
        self._embeddings = embeddings
        self._qdrant = qdrant
        self._graph = self._build_graph() if LANGGRAPH_AVAILABLE else None
        if self._graph is None:
            logger.info("LangGraph unavailable; using deterministic sequential workflow")

    def _build_graph(self) -> Any:
        builder = StateGraph(WorkflowState)
        builder.add_node("interpret", self._interpret_node)
        builder.add_node("validate", self._validate_node)
        builder.add_node("select", self._select_node)
        builder.add_node("respond", self._respond_node)
        builder.add_edge(START, "interpret")
        builder.add_edge("interpret", "validate")
        builder.add_conditional_edges(
            "validate",
            self._route_after_validation,
            {"select": "select", "respond": "respond"},
        )
        builder.add_edge("select", "respond")
        builder.add_edge("respond", END)
        return builder.compile()

    @staticmethod
    def _route_after_validation(state: WorkflowState) -> str:
        if state.get("decision") is WorkflowDecision.RETRIEVE:
            return "select"
        return "respond"

    async def process(
        self,
        session: SessionRecord,
        message: str,
        preferred_language: LanguageCode | None = None,
    ) -> WorkflowResult:
        prior_category = getattr(session, "last_known_category", None)
        if prior_category is None:
            last_category = getattr(session, "last_category", None)
            if last_category is not EmergencyCategory.UNKNOWN:
                prior_category = last_category
        prior_language = (
            session.language
            if session.language is not LanguageCode.UNKNOWN
            else None
        )
        initial: WorkflowState = {
            "session_id": session.session_id,
            "message": redact(message) if self._settings.presidio_enabled else message,
            "protocol_id": session.protocol_id,
            "step_number": session.step_number,
            "preferred_language": preferred_language,
            "prior_observations": list(session.known_observations),
            "prior_category": prior_category,
            "prior_retrieved_category": session.last_retrieved_category,
            "prior_language": prior_language,
            "awaiting_clarification": bool(
                getattr(session, "awaiting_clarification", False)
            ),
            "turn_index": session.message_count + 1,
            "states_visited": [],
        }
        try:
            if self._graph is not None:
                final = await self._graph.ainvoke(initial)
            else:
                final = await self._run_sequential(initial)
            result = self._to_result(final)
        except Exception:
            logger.exception("workflow crashed; using safe internal-error fallback")
            result = self._safe_result(message)

        session.protocol_id = result.document.document_id if result.document else None
        session.step_number = result.step_number
        self._sessions.complete_turn(
            session.session_id,
            observations=result.observations,
            category=result.classification.category,
            language=result.classification.language,
            awaiting_clarification=result.source_type is ResponseSource.CLARIFICATION,
            retrieved_category=result.classification.category if result.source_type is ResponseSource.RETRIEVED_DEMO else None,
        )
        return result

    async def _run_sequential(self, state: WorkflowState) -> WorkflowState:
        state = await self._interpret_node(state)
        state = await self._validate_node(state)
        if state.get("decision") is WorkflowDecision.RETRIEVE:
            state = await self._select_node(state)
        return await self._respond_node(state)

    async def _interpret_node(self, state: WorkflowState) -> WorkflowState:
        visited = list(state.get("states_visited", []))
        visited.append(SessionState.S1_INTERPRETATION)
        card = guidance.CARDS.get(state.get("protocol_id"))
        controls = guidance.DONE | guidance.REPEAT | guidance.STOP
        if card and guidance.is_check(card, state.get("step_number")):
            controls |= guidance.YES | guidance.NO
        if (card and state.get("step_number")
                and guidance.command(state["message"]) in controls):
            return {
                **state,
                "classification": NLPClassification(
                    category=card.scenario, language=card.language, confidence=1,
                    uncertainty=False, clarification_required=False,
                ),
                "classification_source": ClassificationSource.CONTROL,
                "states_visited": visited,
            }
        context = ConversationContext(
            prior_observations=tuple(state.get("prior_observations", [])),
            prior_category=state.get("prior_category"),
            prior_language=state.get("prior_language"),
            awaiting_clarification=bool(state.get("awaiting_clarification", False)),
            turn_index=int(state.get("turn_index", 1)),
        )
        try:
            outcome = await self._nlp.classify(
                state["message"], state.get("preferred_language"), context
            )
            return {
                **state,
                "classification": outcome.classification,
                "classification_source": outcome.source,
                "fallback_reason": outcome.fallback_reason,
                "heuristic_hint": outcome.heuristic_hint,
                "injection_suspected": outcome.injection_suspected,
                "states_visited": visited,
            }
        except Exception:
            logger.exception("NLP interpretation failed; returning safe UNKNOWN classification")
            return {
                **state,
                "classification": self._unknown_classification(state["message"]),
                "classification_source": ClassificationSource.HEURISTIC_FALLBACK,
                "fallback_reason": FallbackReason.INTERNAL_ERROR,
                "heuristic_hint": None,
                "injection_suspected": False,
                "states_visited": visited,
            }

    async def _validate_node(self, state: WorkflowState) -> WorkflowState:
        visited = list(state.get("states_visited", []))
        visited.append(SessionState.S2_VALIDATION)
        classification = state["classification"]
        assert classification is not None
        source = state.get("classification_source", ClassificationSource.LLM)

        if source is ClassificationSource.CONTROL and guidance.command(state["message"]) in guidance.STOP | guidance.NO:
            decision = WorkflowDecision.FALLBACK
        elif source not in (ClassificationSource.LLM, ClassificationSource.CONTROL):
            decision = WorkflowDecision.FALLBACK
        elif classification.category is EmergencyCategory.UNKNOWN:
            decision = WorkflowDecision.CLARIFY
            if state.get("fallback_reason") is None:
                state = {**state, "fallback_reason": FallbackReason.UNKNOWN_CATEGORY}
        elif classification.uncertainty or classification.clarification_required:
            decision = WorkflowDecision.CLARIFY
            state = {**state, "fallback_reason": FallbackReason.AMBIGUOUS_INPUT}
        elif classification.confidence < self._settings.confidence_threshold:
            decision = WorkflowDecision.CLARIFY
            state = {**state, "fallback_reason": FallbackReason.LOW_CONFIDENCE}
        elif classification.language is LanguageCode.UNKNOWN:
            decision = WorkflowDecision.CLARIFY
            state = {**state, "fallback_reason": FallbackReason.UNSUPPORTED_LANGUAGE}
        else:
            decision = WorkflowDecision.RETRIEVE

        return {
            **state,
            "decision": decision,
            "states_visited": visited,
        }

    async def _select_node(self, state: WorkflowState) -> WorkflowState:
        visited = list(state.get("states_visited", []))
        visited.append(SessionState.S3_SELECTION)
        classification = state["classification"]
        assert classification is not None

        try:
            vector = await asyncio.to_thread(
                self._embeddings.embed_query, state["message"]
            )
            hits = await asyncio.to_thread(
                self._qdrant.search,
                vector,
                classification.category,
                classification.language,
                self._settings.corpus_version,
                self._settings.retrieval_limit,
                query_text=state["message"],
            )
        except Exception as exc:
            logger.warning(
                "retrieval subsystem unavailable: %s", type(exc).__name__
            )
            return {
                **state,
                "decision": WorkflowDecision.FALLBACK,
                "fallback_reason": FallbackReason.QDRANT_UNAVAILABLE,
                "document": None,
                "retrieval_score": None,
                "states_visited": visited,
            }

        if not hits:
            return {
                **state,
                "decision": WorkflowDecision.FALLBACK,
                "fallback_reason": FallbackReason.NO_APPROVED_DOCUMENT,
                "document": None,
                "retrieval_score": None,
                "states_visited": visited,
            }

        top_hit = hits[0]
        return {
            **state,
            "document": top_hit.document,
            "retrieval_score": top_hit.score,
            "states_visited": visited,
        }

    async def _respond_node(self, state: WorkflowState) -> WorkflowState:
        visited = list(state.get("states_visited", []))
        visited.append(SessionState.S4_RESPONSE)
        visited.append(SessionState.S5_END)

        classification = state["classification"]
        assert classification is not None
        language = classification.language
        decision = state.get("decision", WorkflowDecision.FALLBACK)
        reason = state.get("fallback_reason")
        document = state.get("document")

        if decision is WorkflowDecision.RETRIEVE and document is not None:
            steps = guidance.sequence(document)
            number = 1
            if state.get("protocol_id") == document.document_id:
                number = state.get("step_number") or len(steps) + 1
                advance = guidance.YES if guidance.is_check(document, number) else guidance.DONE
                if (state.get("classification_source") is ClassificationSource.CONTROL
                        and guidance.command(state["message"]) in advance):
                    number += 1
            if number > len(steps):
                state = {**state, "step_number": None, "step_count": None}
                known = {o.field for o in merge_explicit_observations(
                    state.get("prior_observations", []), classification.observations)}
                questions = (
                    (ObservationField.CONSCIOUSNESS_STATUS, messages.FOLLOWUP_CONSCIOUSNESS),
                    (ObservationField.BREATHING_STATUS, messages.FOLLOWUP_BREATHING),
                    (ObservationField.TIME_SINCE_ONSET, messages.FOLLOWUP_ONSET),
                    (ObservationField.PATIENT_AGE_GROUP, messages.FOLLOWUP_AGE),
                )
                table = next((table for field, table in questions if field not in known),
                             messages.FOLLOWUP_READY)
                assistant_message = messages.fixed_message(table, language)
                state = {**state, "document": document.model_copy(update={"content": steps[-1]})}
            else:
                assistant_message = steps[number - 1]
                state = {**state, "step_number": number, "step_count": len(steps),
                         "document": document.model_copy(update={"content": assistant_message})}
            source_type = ResponseSource.RETRIEVED_DEMO
        elif decision is WorkflowDecision.CLARIFY:
            assistant_message = messages.fixed_message(
                messages.CLARIFICATION_MESSAGE, language
            )
            source_type = ResponseSource.CLARIFICATION
        else:
            source_type = ResponseSource.FALLBACK
            if (state.get("classification_source") is ClassificationSource.CONTROL
                    and guidance.command(state["message"]) in guidance.STOP | guidance.NO):
                assistant_message = messages.fixed_message(messages.GUIDANCE_STOP, language)
            else:
                assistant_message = self._fallback_message(reason, language)

        return {
            **state,
            "assistant_message": assistant_message,
            "source_type": source_type,
            "states_visited": visited,
        }

    @staticmethod
    def _fallback_message(
        reason: FallbackReason | None, language: LanguageCode
    ) -> str:
        if reason is FallbackReason.PROMPT_INJECTION_SUSPECTED:
            return messages.fixed_message(messages.INJECTION_MESSAGE, language)
        if reason is FallbackReason.NO_APPROVED_DOCUMENT:
            return messages.fixed_message(messages.NO_DOCUMENT_MESSAGE, language)
        if reason in {
            FallbackReason.QDRANT_UNAVAILABLE,
        }:
            return messages.fixed_message(
                messages.RETRIEVAL_UNAVAILABLE_MESSAGE, language
            )
        if reason is FallbackReason.INTERNAL_ERROR:
            return messages.fixed_message(messages.INTERNAL_ERROR_MESSAGE, language)
        return messages.fixed_message(messages.UNAVAILABLE_MESSAGE, language)

    def _to_result(self, state: WorkflowState) -> WorkflowResult:
        classification = state.get("classification")
        if classification is None:
            return self._safe_result(state.get("message", ""))
        states_visited = list(state.get("states_visited", []))
        if not states_visited:
            states_visited = [
                SessionState.S1_INTERPRETATION,
                SessionState.S2_VALIDATION,
                SessionState.S4_RESPONSE,
                SessionState.S5_END,
            ]
        return WorkflowResult(
            classification=classification,
            classification_source=state.get(
                "classification_source", ClassificationSource.LLM
            ),
            source_type=state.get("source_type", ResponseSource.FALLBACK),
            assistant_message=state.get("assistant_message")
            or messages.fixed_message(messages.INTERNAL_ERROR_MESSAGE, classification.language),
            states_visited=states_visited,
            observations=merge_explicit_observations(
                state.get("prior_observations", []),
                classification.observations,
            ),
            fallback_reason=state.get("fallback_reason"),
            heuristic_hint=state.get("heuristic_hint"),
            injection_suspected=bool(state.get("injection_suspected", False)),
            step_number=state.get("step_number") if state.get("step_count") else None,
            step_count=state.get("step_count"),
            document=state.get("document") if state.get("source_type") is ResponseSource.RETRIEVED_DEMO else None,
            retrieval_score=state.get("retrieval_score"),
        )

    def _safe_result(self, message: str) -> WorkflowResult:
        classification = self._unknown_classification(message)
        return WorkflowResult(
            classification=classification,
            classification_source=ClassificationSource.HEURISTIC_FALLBACK,
            source_type=ResponseSource.FALLBACK,
            assistant_message=messages.fixed_message(
                messages.INTERNAL_ERROR_MESSAGE, classification.language
            ),
            states_visited=[
                SessionState.S1_INTERPRETATION,
                SessionState.S2_VALIDATION,
                SessionState.S4_RESPONSE,
                SessionState.S5_END,
            ],
            fallback_reason=FallbackReason.INTERNAL_ERROR,
        )

    @staticmethod
    def _unknown_classification(message: str) -> NLPClassification:
        from app.core.security import detect_language_heuristic

        return NLPClassification(
            category=EmergencyCategory.UNKNOWN,
            language=detect_language_heuristic(message),
            confidence=0.0,
            observations=[],
            uncertainty=True,
            clarification_required=True,
        )
