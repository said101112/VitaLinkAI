"""Shared contracts for LLM backends (local Ollama or OpenAI-compatible APIs)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class LLMUnavailableError(RuntimeError):
    """The LLM backend is unreachable, misconfigured or refused the request."""


class LLMModelNotFoundError(LLMUnavailableError):
    """The configured model is not available on the LLM backend."""


class LLMResponseError(RuntimeError):
    """The LLM backend responded but the payload is unusable."""


@dataclass
class LLMHealth:
    available: bool
    model_available: bool = False
    detail: str | None = None
    models: list[str] = field(default_factory=list)


class LLMClient(Protocol):
    async def generate_json(self, system_prompt: str, user_prompt: str) -> str: ...

    async def check_health(self) -> LLMHealth: ...

    async def close(self) -> None: ...
