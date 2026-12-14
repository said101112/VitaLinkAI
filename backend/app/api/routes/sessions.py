"""Session lifecycle endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.deps import ContainerDep
from app.models.schemas import (
    SessionCreateRequest,
    SessionResponse,
    SessionSummaryResponse,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _session_response(record) -> SessionResponse:
    return SessionResponse(
        session_id=record.session_id,
        language=record.language,
        current_state=record.current_state,
        created_at=record.created_at,
        expires_at=record.expires_at,
    )


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    container: ContainerDep, payload: SessionCreateRequest | None = None
) -> SessionResponse:
    preferred = payload.preferred_language if payload else None
    record = container.sessions.create(preferred_language=preferred)
    return _session_response(record)


@router.get("/{session_id}", response_model=SessionResponse)
async def get_session(session_id: UUID, container: ContainerDep) -> SessionResponse:
    record = container.sessions.get(session_id)
    return _session_response(record)


@router.get("/{session_id}/summary", response_model=SessionSummaryResponse)
async def get_session_summary(
    session_id: UUID, container: ContainerDep
) -> SessionSummaryResponse:
    record = container.sessions.summary(session_id)
    return SessionSummaryResponse(
        session_id=record.session_id,
        language=record.language,
        current_state=record.current_state,
        created_at=record.created_at,
        expires_at=record.expires_at,
        message_count=record.message_count,
        last_category=record.last_category,
        last_language=record.last_language,
        observations=list(record.observations.values()),
    )


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(session_id: UUID, container: ContainerDep) -> Response:
    container.sessions.delete(session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
