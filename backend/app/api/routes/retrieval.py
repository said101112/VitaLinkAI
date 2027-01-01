"""Demonstration-only filtered retrieval endpoints."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter

from app.api.deps import ContainerDep
from app.core.exceptions import ServiceUnavailableError
from app.models.enums import DocumentStatus
from app.models.schemas import (
    CorpusListResponse,
    RetrievalResult,
    RetrievalSearchRequest,
    RetrievalSearchResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


@router.post("/search", response_model=RetrievalSearchResponse)
async def search_documents(
    payload: RetrievalSearchRequest, container: ContainerDep
) -> RetrievalSearchResponse:
    version = payload.version or container.settings.corpus_version
    query = payload.query or (
        f"demonstration scenario {payload.scenario.value} language {payload.language.value}"
    )
    try:
        if container.settings.presidio_enabled:
            from app.core.privacy import redact
            query = redact(query)
        vector = await asyncio.to_thread(container.embeddings.embed_query, query)
        results = await asyncio.to_thread(
            container.qdrant.search,
            vector,
            payload.scenario,
            payload.language,
            version,
            payload.limit or container.settings.retrieval_limit,
            query_text=query,
        )
    except Exception as exc:
        logger.warning("retrieval endpoint failed: %s", type(exc).__name__)
        raise ServiceUnavailableError(
            "The demonstration corpus is currently unavailable."
        ) from exc

    serialized = [
        RetrievalResult(document=hit.document, score=hit.score) for hit in results
    ]
    return RetrievalSearchResponse(
        scenario=payload.scenario,
        language=payload.language,
        version=version,
        status=DocumentStatus.APPROVED_DEMO,
        count=len(serialized),
        results=serialized,
    )


@router.get("/documents", response_model=CorpusListResponse)
async def list_documents(container: ContainerDep) -> CorpusListResponse:
    try:
        documents = await asyncio.to_thread(container.qdrant.list_documents)
    except Exception as exc:
        logger.warning("corpus listing failed: %s", type(exc).__name__)
        raise ServiceUnavailableError(
            "The demonstration corpus is currently unavailable."
        ) from exc
    documents.sort(key=lambda document: document.document_id)
    return CorpusListResponse(count=len(documents), documents=documents)
