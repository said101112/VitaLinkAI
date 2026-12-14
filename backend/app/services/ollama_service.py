"""Minimal async client for a locally hosted Ollama server."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


class OllamaUnavailableError(RuntimeError):
    """Ollama is not reachable or returned a server error."""


class OllamaModelNotFoundError(OllamaUnavailableError):
    """The configured model is not installed on the Ollama server."""


class OllamaResponseError(RuntimeError):
    """Ollama responded but the payload is unusable."""


@dataclass
class OllamaHealth:
    available: bool
    model_available: bool = False
    detail: str | None = None
    models: list[str] = field(default_factory=list)


def _normalize_model_name(name: str) -> str:
    cleaned = name.strip().lower()
    if cleaned and ":" not in cleaned:
        return f"{cleaned}:latest"
    return cleaned


def _model_matches(available: str, configured: str) -> bool:
    available_name = _normalize_model_name(available)
    configured_name = _normalize_model_name(configured)
    if available_name == configured_name:
        return True
    if ":" not in configured:
        return available_name.split(":")[0] == configured.lower()
    return False


class OllamaService:
    def __init__(
        self, settings: Settings, client: httpx.AsyncClient | None = None
    ) -> None:
        self._settings = settings
        self._client = client or httpx.AsyncClient(
            base_url=settings.ollama_base_url.rstrip("/"),
            timeout=httpx.Timeout(settings.ollama_timeout_seconds),
        )

    async def list_models(self) -> list[str]:
        try:
            response = await self._client.get(
                "/api/tags", timeout=self._settings.ollama_health_timeout_seconds
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise OllamaUnavailableError(f"Ollama is unavailable: {exc}") from exc
        models = payload.get("models") if isinstance(payload, dict) else None
        if not isinstance(models, list):
            raise OllamaUnavailableError("Ollama returned an invalid model list")
        names: list[str] = []
        for item in models:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                names.append(item["name"])
        return names

    async def check_health(self) -> OllamaHealth:
        try:
            models = await self.list_models()
        except Exception as exc:
            return OllamaHealth(available=False, detail=str(exc))
        model_available = any(
            _model_matches(name, self._settings.ollama_model) for name in models
        )
        detail = None
        if not model_available:
            detail = (
                f"Model {self._settings.ollama_model!r} is not installed. "
                f"Run: ollama pull {self._settings.ollama_model}"
            )
        return OllamaHealth(
            available=True,
            model_available=model_available,
            detail=detail,
            models=models,
        )

    async def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        payload = {
            "model": self._settings.ollama_model,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0,
                "seed": 42,
                "num_predict": 512,
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            response = await self._client.post(
                "/api/chat",
                json=payload,
                timeout=self._settings.ollama_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise OllamaUnavailableError("Ollama request timed out") from exc
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(f"Ollama connection failed: {exc}") from exc

        if response.status_code == 404:
            raise OllamaModelNotFoundError(
                f"Model {self._settings.ollama_model!r} is not installed"
            )
        if response.status_code >= 400:
            raise OllamaUnavailableError(
                f"Ollama returned HTTP {response.status_code}"
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise OllamaResponseError("Ollama returned a non-JSON response") from exc

        message = body.get("message") if isinstance(body, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise OllamaResponseError("Ollama returned an empty message")
        return content

    async def close(self) -> None:
        await self._client.aclose()
