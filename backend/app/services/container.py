"""Service container wiring dependencies for the application."""

from __future__ import annotations

import asyncio
import logging

from app.agents.workflow import EmergencyWorkflow
from app.config import Settings
from app.services.corpus_service import CorpusService
from app.services.embedding_service import EmbeddingService
from app.services.llm_provider import LLMClient
from app.services.nlp_service import NLPService
from app.services.ollama_service import OllamaService
from app.services.openai_compatible_service import OpenAICompatibleService
from app.services.qdrant_service import QdrantService
from app.services.session_service import SessionService

logger = logging.getLogger(__name__)


def build_llm_service(settings: Settings) -> LLMClient:
    if settings.llm_provider == "ollama":
        return OllamaService(settings)
    return OpenAICompatibleService(settings)


class ServiceContainer:
    def __init__(
        self,
        settings: Settings,
        *,
        ollama: LLMClient | None = None,
        embeddings: EmbeddingService | None = None,
        qdrant: QdrantService | None = None,
        sessions: SessionService | None = None,
        corpus: CorpusService | None = None,
    ) -> None:
        self.settings = settings
        self.ollama = ollama or build_llm_service(settings)
        self.embeddings = embeddings or EmbeddingService(settings)
        self.qdrant = qdrant or QdrantService(settings)
        self.sessions = sessions or SessionService(
            ttl_seconds=settings.session_ttl_seconds,
            max_messages=settings.session_max_messages,
        )
        self.corpus = corpus or CorpusService(settings)
        self.nlp = NLPService(self.ollama, settings)
        self.workflow = EmergencyWorkflow(
            settings=settings,
            sessions=self.sessions,
            nlp=self.nlp,
            embeddings=self.embeddings,
            qdrant=self.qdrant,
        )
        self._initialized = False

    async def initialize(self) -> None:
        """Best-effort collection bootstrap.

        Heavy sentence-transformers startup is intentionally deferred to the
        provisioning scripts so that the API can start without downloading a
        multi-gigabyte model.
        """
        if self._initialized or not self.settings.qdrant_auto_init:
            return
        self._initialized = True
        if self.settings.embedding_provider != "hash":
            logger.info(
                "QDRANT_AUTO_INIT skipped for provider=%s; run "
                "scripts/initialize_qdrant.py and scripts/ingest_corpus.py",
                self.settings.embedding_provider,
            )
            return
        try:
            await asyncio.to_thread(
                self.qdrant.ensure_collection, self.embeddings.dimension
            )
            if self.settings.qdrant_auto_ingest:
                load_result = await asyncio.to_thread(self.corpus.load_documents)
                report = await asyncio.to_thread(
                    self.corpus.ingest,
                    load_result.documents,
                    self.embeddings,
                    self.qdrant,
                    force=False,
                    rejected=len(load_result.issues),
                    issues=load_result.issues,
                )
                logger.info(
                    "demo corpus bootstrap complete loaded=%s indexed=%s "
                    "skipped=%s rejected=%s",
                    report.loaded,
                    report.indexed,
                    report.skipped_duplicates,
                    report.rejected,
                )

                reference_path = self.settings.reference_corpus_path
                if reference_path.exists():
                    reference_load = await asyncio.to_thread(
                        self.corpus.load_documents, reference_path
                    )
                    reference_report = await asyncio.to_thread(
                        self.corpus.ingest,
                        reference_load.documents,
                        self.embeddings,
                        self.qdrant,
                        force=False,
                        rejected=len(reference_load.issues),
                        issues=reference_load.issues,
                    )
                    logger.info(
                        "reference corpus bootstrap complete loaded=%s indexed=%s "
                        "skipped=%s rejected=%s",
                        reference_report.loaded,
                        reference_report.indexed,
                        reference_report.skipped_duplicates,
                        reference_report.rejected,
                    )
        except Exception as exc:
            logger.warning(
                "Qdrant bootstrap skipped (service unavailable): %s",
                type(exc).__name__,
            )

    async def close(self) -> None:
        close = getattr(self.ollama, "close", None)
        if close is not None:
            try:
                await close()
            except Exception:  # pragma: no cover - shutdown best effort
                pass
