"""Service container wiring dependencies for the application."""

from __future__ import annotations

import asyncio
import logging

from app.agents.workflow import EmergencyWorkflow
from app.config import Settings
from app.services.corpus_service import CorpusService
from app.services.embedding_service import EmbeddingService
from app.services.nlp_service import NLPService
from app.services.ollama_service import OllamaService
from app.services.qdrant_service import QdrantService
from app.services.session_service import SessionService
from app.services.stt_service import SpeechToTextService
from app.services.tts_service import TextToSpeechService

logger = logging.getLogger(__name__)


class ServiceContainer:
    def __init__(
        self,
        settings: Settings,
        *,
        ollama: OllamaService | None = None,
        embeddings: EmbeddingService | None = None,
        qdrant: QdrantService | None = None,
        sessions: SessionService | None = None,
        corpus: CorpusService | None = None,
        stt: SpeechToTextService | None = None,
        tts: TextToSpeechService | None = None,
    ) -> None:
        self.settings = settings
        self.ollama = ollama or OllamaService(settings)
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
        self.stt = stt or SpeechToTextService(settings)
        self.tts = tts or TextToSpeechService(
            settings, document_loader=self._approved_document_contents
        )
        self._initialized = False

    def _approved_document_contents(self) -> list[str]:
        """Texts the TTS engine may read: APPROVED_DEMO corpus content only."""
        return [document.content for document in self.corpus.load_documents().documents]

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
