"""Tests for the OpenAI-compatible LLM providers (Groq, OpenCode, custom)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest
from qdrant_client import QdrantClient

from app.config import (
    GROQ_DEFAULT_BASE_URL,
    GROQ_DEFAULT_MODEL,
    OPENCODE_DEFAULT_BASE_URL,
    OPENCODE_DEFAULT_MODEL,
    OPENCODE_DEFAULT_MODELS_URL,
)
from app.models.enums import ClassificationSource
from app.services.container import ServiceContainer
from app.services.llm_provider import (
    LLMModelNotFoundError,
    LLMResponseError,
    LLMUnavailableError,
)
from app.services.nlp_service import NLPService
from app.services.ollama_service import OllamaService
from app.services.openai_compatible_service import OpenAICompatibleService
from app.services.qdrant_service import QdrantService

from conftest import make_classification_payload


def _make_service(settings, handler) -> OpenAICompatibleService:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url=settings.effective_llm_base_url or "https://llm.test/v1",
    )
    return OpenAICompatibleService(settings, client=client)


def _run_with_close(service: OpenAICompatibleService, coro):
    async def _runner():
        try:
            return await coro
        finally:
            await service.close()

    return asyncio.run(_runner())


def test_groq_preset_resolves_defaults(make_settings):
    settings = make_settings(llm_provider="groq", llm_api_key="gsk_test")
    assert settings.effective_llm_base_url == GROQ_DEFAULT_BASE_URL
    assert settings.effective_llm_model == GROQ_DEFAULT_MODEL
    assert settings.effective_llm_api_key == "gsk_test"


def test_groq_aliases_and_explicit_overrides(make_settings):
    aliased = make_settings(
        llm_provider="groq",
        groq_api_key="gsk_alias",
        llm_model="openai/gpt-oss-20b",
    )
    assert aliased.effective_llm_api_key == "gsk_alias"
    assert aliased.effective_llm_model == "openai/gpt-oss-20b"

    explicit = make_settings(
        llm_provider="groq",
        groq_api_key="gsk_alias",
        llm_api_key="gsk_explicit",
        llm_base_url="https://proxy.example/v1/",
    )
    assert explicit.effective_llm_api_key == "gsk_explicit"
    assert explicit.effective_llm_base_url == "https://proxy.example/v1"


def test_opencode_preset_resolves_defaults(make_settings):
    settings = make_settings(
        llm_provider="opencode", opencode_api_key="oc_sk_test"
    )
    assert settings.effective_llm_base_url == OPENCODE_DEFAULT_BASE_URL
    assert settings.effective_llm_model == OPENCODE_DEFAULT_MODEL
    assert settings.effective_llm_api_key == "oc_sk_test"


def test_blank_strings_fall_back_to_presets(make_settings):
    settings = make_settings(
        llm_provider="groq",
        llm_api_key="   ",
        llm_model="",
        llm_base_url="",
        groq_api_key="gsk_test",
    )
    assert settings.effective_llm_api_key == "gsk_test"
    assert settings.effective_llm_model == GROQ_DEFAULT_MODEL
    assert settings.effective_llm_base_url == GROQ_DEFAULT_BASE_URL


def test_invalid_llm_provider_is_rejected(make_settings):
    with pytest.raises(ValueError):
        make_settings(llm_provider="unknown-provider")


def test_generate_json_calls_chat_completions(make_settings):
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"category":"BURN"}'}}]},
        )

    settings = make_settings(llm_provider="groq", llm_api_key="gsk_secret")
    service = _make_service(settings, handler)
    raw = _run_with_close(
        service, service.generate_json("system prompt", "user prompt")
    )

    assert raw == '{"category":"BURN"}'
    assert captured["url"] == f"{GROQ_DEFAULT_BASE_URL}/chat/completions"
    assert captured["auth"] == "Bearer gsk_secret"
    body = captured["body"]
    assert body["model"] == GROQ_DEFAULT_MODEL
    assert body["stream"] is False
    assert body["temperature"] == 0
    assert body["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "user prompt"},
    ]


def test_generate_json_accepts_content_parts(make_settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": [
                                {"type": "text", "text": '{"category":'},
                                {"type": "text", "text": '"CHOKING"}'},
                            ]
                        }
                    }
                ]
            },
        )

    settings = make_settings(llm_provider="groq", llm_api_key="gsk_secret")
    service = _make_service(settings, handler)
    raw = _run_with_close(service, service.generate_json("sys", "user"))
    assert raw == '{"category":"CHOKING"}'


@pytest.mark.parametrize(
    ("status", "error_type"),
    [
        (401, LLMUnavailableError),
        (403, LLMUnavailableError),
        (404, LLMModelNotFoundError),
        (429, LLMUnavailableError),
        (500, LLMUnavailableError),
    ],
)
def test_generate_json_maps_http_errors(
    make_settings, status, error_type
):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": "provider error"})

    settings = make_settings(llm_provider="groq", llm_api_key="gsk_secret")
    service = _make_service(settings, handler)
    with pytest.raises(error_type):
        _run_with_close(service, service.generate_json("sys", "user"))


@pytest.mark.parametrize(
    "response_kwargs",
    [
        {"json": {"choices": []}},
        {"json": {"choices": [{"message": {"content": ""}}]}},
        {"content": b"not-json", "headers": {"Content-Type": "text/plain"}},
    ],
)
def test_generate_json_rejects_unusable_payloads(
    make_settings, response_kwargs
):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, **response_kwargs)

    settings = make_settings(llm_provider="groq", llm_api_key="gsk_secret")
    service = _make_service(settings, handler)
    with pytest.raises(LLMResponseError):
        _run_with_close(service, service.generate_json("sys", "user"))


def test_missing_configuration_degrades_cleanly(make_settings):
    settings = make_settings(
        llm_provider="openai_compatible",
        llm_api_key="some-key",
        llm_base_url=None,
        llm_model=None,
    )
    service = OpenAICompatibleService(settings, client=httpx.AsyncClient())
    try:
        health = asyncio.run(service.check_health())
        assert health.available is False
        assert "LLM_BASE_URL" in (health.detail or "")
        with pytest.raises(LLMUnavailableError):
            asyncio.run(service.generate_json("sys", "user"))
    finally:
        asyncio.run(service.close())


def test_missing_api_key_is_reported(make_settings):
    settings = make_settings(
        llm_provider="groq",
        llm_api_key=None,
        groq_api_key=None,
        opencode_api_key=None,
    )
    service = _make_service(
        settings,
        lambda request: httpx.Response(500),
    )
    health = _run_with_close(service, service.check_health())
    assert health.available is False
    assert "API key" in (health.detail or "")


def test_health_lists_models_with_bearer_auth(make_settings):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": GROQ_DEFAULT_MODEL},
                    {"id": "openai/gpt-oss-20b"},
                ]
            },
        )

    settings = make_settings(llm_provider="groq", llm_api_key="gsk_secret")
    service = _make_service(settings, handler)
    health = _run_with_close(service, service.check_health())

    assert health.available is True
    assert health.model_available is True
    assert health.models == [GROQ_DEFAULT_MODEL, "openai/gpt-oss-20b"]
    assert str(seen[0].url) == f"{GROQ_DEFAULT_BASE_URL}/models"
    assert seen[0].headers["authorization"] == "Bearer gsk_secret"


def test_health_detects_missing_model(make_settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"id": "other/model"}]})

    settings = make_settings(
        llm_provider="groq", llm_api_key="gsk_secret", llm_model="missing/model"
    )
    service = _make_service(settings, handler)
    health = _run_with_close(service, service.check_health())

    assert health.available is True
    assert health.model_available is False
    assert "not listed" in (health.detail or "")


def test_health_reports_invalid_api_key(make_settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid key"})

    settings = make_settings(llm_provider="groq", llm_api_key="gsk_bad")
    service = _make_service(settings, handler)
    health = _run_with_close(service, service.check_health())

    assert health.available is False
    assert "API key" in (health.detail or "")


def test_opencode_health_uses_catalog_models_endpoint(make_settings):
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(
            200,
            json={"data": [{"id": f"opencode/{OPENCODE_DEFAULT_MODEL}"}]},
        )

    settings = make_settings(
        llm_provider="opencode", opencode_api_key="oc_sk_test"
    )
    service = _make_service(settings, handler)
    health = _run_with_close(service, service.check_health())

    assert seen == [OPENCODE_DEFAULT_MODELS_URL]
    assert health.available is True
    assert health.model_available is True


def test_nlp_classifies_with_openai_compatible_provider(make_settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(make_classification_payload())
                        }
                    }
                ]
            },
        )

    settings = make_settings(llm_provider="groq", llm_api_key="gsk_secret")
    service = _make_service(settings, handler)

    async def _classify():
        try:
            return await NLPService(service, settings).classify(
                "Une personne saigne beaucoup au niveau du bras."
            )
        finally:
            await service.close()

    outcome = asyncio.run(_classify())
    assert outcome.source is ClassificationSource.LLM
    assert outcome.classification.category.value == "EXTERNAL_BLEEDING"


def test_container_selects_provider_from_settings(make_settings):
    settings = make_settings(llm_provider="groq", llm_api_key="gsk_secret")
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    container = ServiceContainer(settings, qdrant=qdrant)
    try:
        assert isinstance(container.ollama, OpenAICompatibleService)
    finally:
        asyncio.run(container.close())


def test_container_keeps_ollama_by_default(make_settings):
    settings = make_settings()
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    container = ServiceContainer(settings, qdrant=qdrant)
    try:
        assert isinstance(container.ollama, OllamaService)
    finally:
        asyncio.run(container.close())
