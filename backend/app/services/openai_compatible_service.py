"""Async client for OpenAI-compatible chat completions APIs.

Supports hosted providers such as Groq and OpenCode Console, or any custom
OpenAI-compatible gateway. The model only returns the strict JSON
classification consumed by the deterministic workflow.
"""

from __future__ import annotations

import logging

import httpx

from app.config import OPENCODE_DEFAULT_BASE_URL, OPENCODE_DEFAULT_MODELS_URL, Settings
from app.services.llm_provider import (
    LLMHealth,
    LLMModelNotFoundError,
    LLMResponseError,
    LLMUnavailableError,
)

logger = logging.getLogger(__name__)


def _normalize_model_id(name: str) -> str:
    cleaned = name.strip().lower()
    if cleaned.startswith("opencode/"):
        cleaned = cleaned[len("opencode/") :]
    return cleaned


def _model_id_matches(available: str, configured: str) -> bool:
    return _normalize_model_id(available) == _normalize_model_id(configured)


class OpenAICompatibleService:
    def __init__(
        self, settings: Settings, client: httpx.AsyncClient | None = None
    ) -> None:
        self._settings = settings
        self._api_key = settings.effective_llm_api_key
        self._base_url = settings.effective_llm_base_url
        self._model = settings.effective_llm_model
        if client is not None:
            self._client = client
        else:
            kwargs: dict = {
                "timeout": httpx.Timeout(settings.llm_timeout_seconds),
            }
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = httpx.AsyncClient(**kwargs)

    @property
    def provider(self) -> str:
        return self._settings.llm_provider

    @property
    def model(self) -> str:
        return self._model

    @property
    def base_url(self) -> str | None:
        return self._base_url

    def _configuration_error(self) -> str | None:
        provider = self.provider
        if not self._base_url:
            return (
                f"LLM_BASE_URL is not configured for provider {provider!r}."
            )
        if not self._model:
            return f"LLM_MODEL is not configured for provider {provider!r}."
        if not self._api_key:
            return (
                f"No API key configured for provider {provider!r}. Set "
                "LLM_API_KEY (or GROQ_API_KEY / OPENCODE_API_KEY)."
            )
        return None

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _models_url(self) -> str:
        if (
            self.provider == "opencode"
            and self._base_url
            and self._base_url.rstrip("/") == OPENCODE_DEFAULT_BASE_URL
        ):
            return OPENCODE_DEFAULT_MODELS_URL
        return "/models"

    async def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        config_error = self._configuration_error()
        if config_error:
            raise LLMUnavailableError(config_error)

        payload = {
            "model": self._model,
            "stream": False,
            "temperature": 0,
            "max_tokens": 512,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            response = await self._client.post(
                "/chat/completions",
                json=payload,
                headers=self._headers(),
                timeout=self._settings.llm_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise LLMUnavailableError(
                f"{self.provider} request timed out"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(
                f"{self.provider} connection failed: {exc}"
            ) from exc

        if response.status_code in (401, 403):
            raise LLMUnavailableError(
                f"{self.provider} rejected the API key "
                f"(HTTP {response.status_code})"
            )
        if response.status_code == 404:
            raise LLMModelNotFoundError(
                f"Model {self._model!r} or endpoint not found for provider "
                f"{self.provider!r}; check LLM_MODEL and LLM_BASE_URL"
            )
        if response.status_code == 429:
            raise LLMUnavailableError(
                f"{self.provider} rate limit reached (HTTP 429)"
            )
        if response.status_code >= 400:
            raise LLMUnavailableError(
                f"{self.provider} returned HTTP {response.status_code}"
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise LLMResponseError(
                f"{self.provider} returned a non-JSON response"
            ) from exc

        choices = body.get("choices") if isinstance(body, dict) else None
        first = (
            choices[0]
            if isinstance(choices, list) and choices and isinstance(choices[0], dict)
            else None
        )
        message = first.get("message") if isinstance(first, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            content = "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
        if not isinstance(content, str) or not content.strip():
            raise LLMResponseError(f"{self.provider} returned an empty message")
        return content

    async def check_health(self) -> LLMHealth:
        config_error = self._configuration_error()
        if config_error:
            return LLMHealth(available=False, detail=config_error)
        try:
            response = await self._client.get(
                self._models_url(),
                headers=self._headers(),
                timeout=self._settings.llm_health_timeout_seconds,
            )
        except Exception as exc:
            return LLMHealth(available=False, detail=str(exc))

        if response.status_code in (401, 403):
            return LLMHealth(
                available=False,
                detail=(
                    f"{self.provider} rejected the API key "
                    f"(HTTP {response.status_code})"
                ),
            )
        if response.status_code >= 400:
            return LLMHealth(
                available=False,
                detail=(
                    f"{self.provider} model list returned HTTP "
                    f"{response.status_code}; check LLM_BASE_URL"
                ),
            )
        try:
            payload = response.json()
        except ValueError:
            return LLMHealth(
                available=False,
                detail=f"{self.provider} returned an invalid model list",
            )
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, list):
            return LLMHealth(
                available=False,
                detail=f"{self.provider} returned an invalid model list",
            )
        names = [
            item["id"]
            for item in data
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        ]
        model_available = any(
            _model_id_matches(name, self._model) for name in names
        )
        detail = None
        if not model_available:
            detail = (
                f"Model {self._model!r} was not listed by {self.provider}. "
                "Check LLM_MODEL or list models with GET "
                f"{self._base_url}/models"
            )
        return LLMHealth(
            available=True,
            model_available=model_available,
            detail=detail,
            models=names,
        )

    async def close(self) -> None:
        await self._client.aclose()
