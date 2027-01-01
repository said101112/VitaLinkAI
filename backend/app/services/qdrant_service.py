"""Qdrant collection management and strictly filtered retrieval."""

from __future__ import annotations

import logging
import re
import zlib
import uuid
from collections import Counter
from typing import Any

from qdrant_client import QdrantClient, models

from app.config import Settings
from app.models.enums import DocumentStatus, EmergencyCategory, LanguageCode
from app.models.schemas import CorpusDocument, RetrievalResult

logger = logging.getLogger(__name__)

POINT_NAMESPACE = uuid.UUID("7c9d8f9e-3b6b-4f2b-9f31-2c5d0a7e7b10")
PAYLOAD_INDEXES = ("document_id", "scenario", "language", "version", "status")


def lexical_vector(text: str) -> models.SparseVector:
    counts = Counter(zlib.crc32(token.encode("utf8")) for token in re.findall(r"\w+", text.casefold()))
    return models.SparseVector(indices=list(counts), values=list(counts.values()))


class QdrantUnavailableError(RuntimeError):
    """Qdrant could not be reached or answered unexpectedly."""


class QdrantService:
    def __init__(self, settings: Settings, client: QdrantClient | None = None) -> None:
        self._settings = settings
        self._client = client or QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
            timeout=settings.qdrant_timeout_seconds,
        )

    @property
    def client(self) -> QdrantClient:
        return self._client

    @property
    def collection_name(self) -> str:
        return self._settings.qdrant_collection

    @staticmethod
    def point_id(document_id: str) -> str:
        return str(uuid.uuid5(POINT_NAMESPACE, document_id))

    def check_health(self) -> bool:
        try:
            self._client.get_collections()
            return True
        except Exception as exc:
            logger.debug("qdrant health check failed: %s", type(exc).__name__)
            return False

    def collection_exists(self) -> bool:
        try:
            return bool(self._client.collection_exists(self.collection_name))
        except Exception as exc:
            raise QdrantUnavailableError("Qdrant is unavailable") from exc

    def ensure_collection(self, vector_size: int, recreate: bool = False) -> str:
        if vector_size <= 0:
            raise ValueError("vector_size must be positive")
        try:
            if recreate and self.collection_exists():
                logger.warning("recreating Qdrant collection %s", self.collection_name)
                self._client.delete_collection(self.collection_name)
            if not self.collection_exists():
                logger.info(
                    "creating Qdrant collection=%s vector_size=%s",
                    self.collection_name,
                    vector_size,
                )
                self._client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config={"dense": models.VectorParams(size=vector_size, distance=models.Distance.COSINE)}
                    if self._settings.hybrid_search else models.VectorParams(size=vector_size, distance=models.Distance.COSINE),
                    sparse_vectors_config={"lexical": models.SparseVectorParams()}
                    if self._settings.hybrid_search else None,
                )
            existing = self._client.get_collection(self.collection_name)
            actual_size = _extract_vector_size(existing)
            if actual_size is not None and actual_size != vector_size:
                raise QdrantUnavailableError(
                    f"Collection {self.collection_name!r} uses vector size "
                    f"{actual_size}, but the embedding provider produces "
                    f"{vector_size}. Recreate and re-ingest the collection."
                )
            for field_name in PAYLOAD_INDEXES:
                self._create_payload_index(field_name)
            return self.collection_name
        except QdrantUnavailableError:
            raise
        except Exception as exc:
            raise QdrantUnavailableError(f"Could not initialize Qdrant: {exc}") from exc

    def _create_payload_index(self, field_name: str) -> None:
        try:
            self._client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field_name,
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
        except Exception as exc:
            message = str(exc).lower()
            if "already exists" in message or "exists" in message:
                return
            logger.debug("payload index %s not created: %s", field_name, exc)

    def upsert_documents(
        self, documents: list[CorpusDocument], vectors: list[list[float]]
    ) -> int:
        if not documents:
            return 0
        if len(documents) != len(vectors):
            raise ValueError("documents and vectors must have the same length")
        points = [
            models.PointStruct(
                id=self.point_id(document.document_id),
                vector={"dense": vector, "lexical": lexical_vector(document.content)}
                if self._settings.hybrid_search else vector,
                payload=document.model_dump(mode="json"),
            )
            for document, vector in zip(documents, vectors)
        ]
        try:
            self._client.upsert(
                collection_name=self.collection_name,
                points=points,
                wait=True,
            )
        except Exception as exc:
            raise QdrantUnavailableError(f"Qdrant upsert failed: {exc}") from exc
        return len(points)

    def find_existing_document_ids(self, document_ids: list[str]) -> set[str]:
        if not document_ids:
            return set()
        try:
            existing: set[str] = set()
            offset: Any = None
            while True:
                points, offset = self._client.scroll(
                    collection_name=self.collection_name,
                    limit=256,
                    offset=offset,
                    with_payload=["document_id"],
                    with_vectors=False,
                )
                for point in points:
                    payload = point.payload or {}
                    document_id = payload.get("document_id")
                    if document_id:
                        existing.add(str(document_id))
                if offset is None:
                    break
            return existing.intersection(document_ids)
        except Exception as exc:
            raise QdrantUnavailableError(f"Qdrant scroll failed: {exc}") from exc

    def search(
        self,
        query_vector: list[float],
        scenario: EmergencyCategory,
        language: LanguageCode,
        version: str,
        limit: int | None = None,
        score_threshold: float | None = None,
        query_text: str = "",
    ) -> list[RetrievalResult]:
        """Search with mandatory scenario/language/version/approval filters.

        The category selected by the deterministic layer is never expanded.
        """
        if scenario is EmergencyCategory.UNKNOWN or language is LanguageCode.UNKNOWN:
            return []

        query_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="scenario", match=models.MatchValue(value=scenario.value)
                ),
                models.FieldCondition(
                    key="language", match=models.MatchValue(value=language.value)
                ),
                models.FieldCondition(
                    key="version", match=models.MatchValue(value=version)
                ),
                models.FieldCondition(
                    key="status",
                    match=models.MatchValue(value=DocumentStatus.APPROVED_DEMO.value),
                ),
            ]
        )
        search_limit = limit or self._settings.retrieval_limit
        threshold = (
            score_threshold
            if score_threshold is not None
            else self._settings.retrieval_score_threshold
        )

        try:
            if self._settings.hybrid_search:
                sparse = lexical_vector(query_text)
                branches = [models.Prefetch(query=query_vector, using="dense",
                                            filter=query_filter, limit=search_limit * 4)]
                if sparse.indices:
                    branches.append(models.Prefetch(query=sparse, using="lexical",
                                                     filter=query_filter, limit=search_limit * 4))
                hits = self._client.query_points(
                    collection_name=self.collection_name, prefetch=branches,
                    query=models.FusionQuery(fusion=models.Fusion.RRF),
                    query_filter=query_filter, limit=search_limit, with_payload=True,
                    score_threshold=threshold or None,
                ).points
            elif hasattr(self._client, "query_points"):
                response = self._client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    query_filter=query_filter,
                    limit=search_limit,
                    score_threshold=threshold if threshold > 0 else None,
                    with_payload=True,
                    with_vectors=False,
                )
                hits = list(response.points)
            else:  # pragma: no cover - compatibility with older clients
                hits = list(
                    self._client.search(
                        collection_name=self.collection_name,
                        query_vector=query_vector,
                        query_filter=query_filter,
                        limit=search_limit,
                        score_threshold=threshold if threshold > 0 else None,
                        with_payload=True,
                        with_vectors=False,
                    )
                )
        except Exception as exc:
            raise QdrantUnavailableError(f"Qdrant search failed: {exc}") from exc

        results: list[RetrievalResult] = []
        for hit in hits:
            payload = hit.payload or {}
            try:
                document = CorpusDocument.model_validate(payload)
            except Exception:
                logger.warning(
                    "discarding invalid Qdrant payload for point %s", hit.id
                )
                continue
            if (
                document.status is not DocumentStatus.APPROVED_DEMO
                or document.scenario is not scenario
                or document.language is not language
                or document.version != version
            ):
                logger.warning(
                    "discarding document %s that violates retrieval filters",
                    document.document_id,
                )
                continue
            results.append(
                RetrievalResult(document=document, score=float(hit.score or 0.0))
            )
        return results

    def list_documents(self) -> list[CorpusDocument]:
        try:
            documents: list[CorpusDocument] = []
            offset: Any = None
            while True:
                points, offset = self._client.scroll(
                    collection_name=self.collection_name,
                    limit=256,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False,
                )
                for point in points:
                    try:
                        documents.append(CorpusDocument.model_validate(point.payload or {}))
                    except Exception:
                        logger.warning("skipping invalid stored payload %s", point.id)
                if offset is None:
                    break
            return documents
        except Exception as exc:
            raise QdrantUnavailableError(f"Qdrant scroll failed: {exc}") from exc


def _extract_vector_size(collection_info: Any) -> int | None:
    try:
        vectors = collection_info.config.params.vectors
        if hasattr(vectors, "size"):
            return int(vectors.size)
        if isinstance(vectors, dict):
            first = next(iter(vectors.values()), None)
            if hasattr(first, "size"):
                return int(first.size)
    except Exception:
        return None
    return None
