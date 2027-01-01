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
import re
from typing import Any

from app.agents.state import (
    WorkflowResult,
    WorkflowState,
    merge_explicit_observations,
)
from app.config import Settings
from app.core import messages
from app.models.enums import (
    ClassificationSource,
    DocumentStatus,
    EmergencyCategory,
    FallbackReason,
    LanguageCode,
    ObservationStatus,
    ResponseSource,
    SessionState,
    WorkflowDecision,
)
from app.models.schemas import NLPClassification, Observation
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


def build_retrieval_query(message: str, observations: list[Observation]) -> str:
    parts = [message.strip()]
    seen = parts[0].casefold()
    for observation in observations:
        if observation.status is not ObservationStatus.KNOWN:
            continue
        value = observation.value.strip()
        if value and value.casefold() not in seen:
            parts.append(value)
            seen = f"{seen} {value.casefold()}"
    return " ".join(part for part in parts if part)[:2000]


_STEP_HEADING = "Étapes premiers secours"
_STEP_MARKER_RE = re.compile(r"(?:^|\s)(\d{1,2})\.\s+")


def format_reference_content(content: str) -> str:
    heading_index = content.find(_STEP_HEADING)
    has_heading = heading_index >= 0
    if has_heading:
        before = content[:heading_index].strip()
        steps_text = content[heading_index + len(_STEP_HEADING) :].strip()
    else:
        before = ""
        steps_text = content.strip()

    steps_text = re.sub(r"(?:^|\s)\d{1,2}\.\s*$", "", steps_text).strip()
    matches = list(_STEP_MARKER_RE.finditer(steps_text))
    blocks = [block for block in (before, f"**{_STEP_HEADING}**" if has_heading else "") if block]

    if not matches:
        if steps_text:
            blocks.append(steps_text)
        return "\n\n".join(blocks)

    intro = steps_text[: matches[0].start()].strip()
    if intro:
        if not has_heading and matches[0].group(1) != "1":
            blocks.append(f"**1.** {intro}")
        else:
            blocks.append(intro)
    for index, match in enumerate(matches):
        start = match.end()
        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(steps_text)
        )
        step_text = steps_text[start:end].strip()
        if step_text:
            blocks.append(f"**{match.group(1)}.** {step_text}")
    return "\n\n".join(blocks)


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
            "message": message,
            "preferred_language": preferred_language,
            "prior_observations": list(session.known_observations),
            "prior_category": prior_category,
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

        self._sessions.complete_turn(
            session.session_id,
            observations=result.observations,
            category=result.classification.category,
            language=result.classification.language,
            awaiting_clarification=result.source_type is ResponseSource.CLARIFICATION,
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

        if source not in {
            ClassificationSource.LLM,
            ClassificationSource.SAFETY_OVERRIDE,
        }:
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

        retrieval_query = build_retrieval_query(
            state["message"],
            [
                *state.get("prior_observations", []),
                *classification.observations,
            ],
        )
        try:
            vector = await asyncio.to_thread(
                self._embeddings.embed_query, retrieval_query
            )
            hits = await asyncio.to_thread(
                self._qdrant.search,
                vector,
                classification.category,
                classification.language,
                self._settings.corpus_version,
                self._settings.retrieval_limit,
                query_text=retrieval_query,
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
            content = document.content
            if document.status is DocumentStatus.APPROVED_REFERENCE:
                header = messages.fixed_message(
                    messages.REFERENCE_CONTENT_HEADER, language
                )
                source_label = messages.fixed_message(
                    messages.REFERENCE_SOURCE_LABEL, language
                )
                header = f"{header}\n{source_label} {document.source}"
                footer = messages.fixed_message(
                    messages.REFERENCE_CONTENT_FOOTER, language
                )
                content = format_reference_content(document.content)
                source_type = ResponseSource.RETRIEVED_REFERENCE
            else:
                header = messages.fixed_message(messages.DEMO_CONTENT_HEADER, language)
                footer = messages.fixed_message(messages.DEMO_CONTENT_FOOTER, language)
                source_type = ResponseSource.RETRIEVED_DEMO
            assistant_message = f"{header}\n\n{content}\n\n{footer}"
        elif decision is WorkflowDecision.CLARIFY:
            assistant_message = messages.fixed_message(
                messages.CLARIFICATION_MESSAGE, language
            )
            source_type = ResponseSource.CLARIFICATION
        else:
            source_type = ResponseSource.FALLBACK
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
            document=state.get("document"),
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
