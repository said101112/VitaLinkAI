"""Independent health checks.

The API stays available when the LLM provider or Qdrant are down.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter

from app.api.deps import ContainerDep
from app.config import get_settings
from app.models.schemas import HealthResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(container: ContainerDep) -> HealthResponse:
    ollama_status = "unavailable"
    try:
        llm_health = await container.ollama.check_health()
        if llm_health.available:
            ollama_status = "available" if llm_health.model_available else "model_missing"
    except Exception as exc:
        logger.warning("llm health check failed: %s", type(exc).__name__)

    qdrant_status = "unavailable"
    try:
        qdrant_ok = await asyncio.to_thread(container.qdrant.check_health)
        qdrant_status = "available" if qdrant_ok else "unavailable"
    except Exception as exc:
        logger.warning("qdrant health check failed: %s", type(exc).__name__)

    services = {
        "api": "available",
        "ollama": ollama_status,
        "qdrant": qdrant_status,
    }
    overall = (
        "healthy"
        if ollama_status == "available" and qdrant_status == "available"
        else "degraded"
    )
    settings = container.settings
    return HealthResponse(
        status=overall,
        version=settings.app_version,
        environment=settings.environment,
        services=services,
        llm_provider=settings.llm_provider,
        ollama_model=settings.effective_llm_model or "unconfigured",
        collection=settings.qdrant_collection,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/health/live", include_in_schema=False)
async def liveness() -> dict:
    return {"status": "ok", "version": get_settings().app_version}
