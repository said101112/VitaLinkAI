"""Conversation message endpoint."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter

from app.api.deps import ContainerDep
from app.core.exceptions import ValidationAppError
from app.core.guidance import is_check
from app.core.messages import DISCLAIMER
from app.models.schemas import MessageRequest, MessageResponse

router = APIRouter(prefix="/sessions", tags=["messages"])


@router.post("/{session_id}/messages", response_model=MessageResponse)
async def post_message(
    session_id: UUID, payload: MessageRequest, container: ContainerDep
) -> MessageResponse:
    settings = container.settings
    if len(payload.content) > settings.max_message_length:
        raise ValidationAppError(
            f"Message exceeds the maximum length of {settings.max_message_length} characters."
        )

    async with container.sessions.get(session_id).turn_lock:
        return await _process(session_id, payload, container)


async def _process(
    session_id: UUID, payload: MessageRequest, container: ContainerDep
) -> MessageResponse:
    session = container.sessions.start_turn(session_id)
    preferred = payload.preferred_language or (
        session.language if session.language.value != "UNKNOWN" else None
    )
    result = await container.workflow.process(session, payload.content, preferred)

    return MessageResponse(
        session_id=session.session_id,
        state=session.current_state,
        language=result.classification.language,
        classification=result.classification,
        classification_source=result.classification_source,
        confidence=result.classification.confidence,
        uncertainty=result.classification.uncertainty,
        clarification_required=result.classification.clarification_required,
        source_type=result.source_type,
        assistant_message=result.assistant_message,
        requires_answer=bool(
            result.document and is_check(result.document, result.step_number)
        ),
        step_number=result.step_number,
        step_count=result.step_count,
        document=result.document,
        retrieval_score=result.retrieval_score,
        fallback_reason=result.fallback_reason,
        heuristic_hint=result.heuristic_hint,
        prompt_injection_suspected=result.injection_suspected,
        disclaimer=DISCLAIMER,
        states_visited=result.states_visited,
        timestamp=datetime.now(timezone.utc),
        session_expires_at=session.expires_at,
    )
