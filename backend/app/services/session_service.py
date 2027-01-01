"""In-memory session store with a database-ready interface."""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable

from app.core.exceptions import (
    SessionExpiredError,
    SessionLimitError,
    SessionNotFoundError,
)
from app.models.enums import (
    EmergencyCategory,
    LanguageCode,
    ObservationField,
    ObservationStatus,
    SessionState,
)
from app.models.schemas import Observation

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class SessionRecord:
    session_id: uuid.UUID
    language: LanguageCode
    current_state: SessionState
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    message_count: int = 0
    last_category: EmergencyCategory | None = None
    last_known_category: EmergencyCategory | None = None
    last_retrieved_category: EmergencyCategory | None = None
    last_language: LanguageCode | None = None
    awaiting_clarification: bool = False
    observations: dict[ObservationField, Observation] = field(default_factory=dict)

    @property
    def known_observations(self) -> list[Observation]:
        return [
            observation
            for observation in self.observations.values()
            if observation.status is ObservationStatus.KNOWN
        ]


class SessionService:
    """Thread-safe in-memory store.

    The public methods form the interface a future persistent repository can
    implement without changing routes or the workflow.
    """

    def __init__(
        self,
        ttl_seconds: int = 3600,
        max_messages: int = 100,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._ttl = timedelta(seconds=ttl_seconds)
        self._max_messages = max_messages
        self._now = now or _utc_now
        self._sessions: dict[uuid.UUID, SessionRecord] = {}
        self._lock = threading.RLock()

    def create(
        self, preferred_language: LanguageCode | None = None
    ) -> SessionRecord:
        now = self._now()
        record = SessionRecord(
            session_id=uuid.uuid4(),
            language=preferred_language or LanguageCode.UNKNOWN,
            current_state=SessionState.S0_WELCOME,
            created_at=now,
            updated_at=now,
            expires_at=now + self._ttl,
        )
        with self._lock:
            self._sessions[record.session_id] = record
            self._cleanup_locked(now)
        logger.info("session created id=%s language=%s", record.session_id, record.language.value)
        return record

    def get(self, session_id: uuid.UUID) -> SessionRecord:
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                raise SessionNotFoundError()
            if self._is_expired(record, self._now()):
                raise SessionExpiredError()
            return record

    def start_turn(self, session_id: uuid.UUID) -> SessionRecord:
        record = self.get(session_id)
        with self._lock:
            if record.message_count >= self._max_messages:
                raise SessionLimitError()
            record.current_state = SessionState.S1_INTERPRETATION
            record.updated_at = self._now()
            return record

    def complete_turn(
        self,
        session_id: uuid.UUID,
        *,
        observations: list[Observation],
        category: EmergencyCategory | None,
        language: LanguageCode | None,
        awaiting_clarification: bool = False,
        retrieved_category: EmergencyCategory | None = None,
    ) -> SessionRecord:
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                raise SessionNotFoundError()
            record.message_count += 1
            record.current_state = SessionState.S5_END
            record.updated_at = self._now()
            record.awaiting_clarification = awaiting_clarification
            record.last_retrieved_category = retrieved_category
            if category is not None:
                record.last_category = category
                if category is not EmergencyCategory.UNKNOWN:
                    record.last_known_category = category
            if language is not None and language is not LanguageCode.UNKNOWN:
                record.language = language
                record.last_language = language
            for observation in observations:
                if observation.status is not ObservationStatus.KNOWN:
                    continue
                record.observations[observation.field] = observation
            return record

    def summary(self, session_id: uuid.UUID) -> SessionRecord:
        return self.get(session_id)

    def delete(self, session_id: uuid.UUID) -> None:
        with self._lock:
            if session_id not in self._sessions:
                raise SessionNotFoundError()
            self._sessions.pop(session_id, None)

    def count(self) -> int:
        with self._lock:
            return len(self._sessions)

    def cleanup_expired(self) -> int:
        with self._lock:
            return self._cleanup_locked(self._now())

    def _cleanup_locked(self, now: datetime) -> int:
        expired = [
            session_id
            for session_id, record in self._sessions.items()
            if self._is_expired(record, now)
        ]
        for session_id in expired:
            self._sessions.pop(session_id, None)
        return len(expired)

    @staticmethod
    def _is_expired(record: SessionRecord, now: datetime) -> bool:
        expires_at = record.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return now >= expires_at
