"""Optional live integration tests.

Run after `docker compose up` has initialized the stack:

    $env:INTEGRATION_API_BASE_URL="http://localhost:8080/api"
    python -m pytest backend/tests/test_live_integration.py -m integration -q
"""

from __future__ import annotations

import os

import httpx
import pytest

BASE_URL = os.getenv("INTEGRATION_API_BASE_URL")

pytestmark = pytest.mark.integration


def _skip_without_stack() -> str:
    if not BASE_URL:
        pytest.skip("INTEGRATION_API_BASE_URL is not set")
    return BASE_URL.rstrip("/")


def test_live_health():
    base = _skip_without_stack()
    response = httpx.get(f"{base}/health", timeout=10)
    assert response.status_code == 200
    body = response.json()
    assert body["services"]["api"] == "available"


def test_live_corpus_retrieval():
    base = _skip_without_stack()
    response = httpx.post(
        f"{base}/retrieval/search",
        json={
            "scenario": "EXTERNAL_BLEEDING",
            "language": "FR",
            "query": "saignement au bras",
        },
        timeout=30,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["count"] >= 1
    assert all(
        result["document"]["language"] == "FR" for result in body["results"]
    )


def test_live_session_creation():
    base = _skip_without_stack()
    response = httpx.post(f"{base}/sessions", json={}, timeout=10)
    assert response.status_code == 201
    assert response.json()["session_id"]
