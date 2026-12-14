"""Local embedding providers.

Two providers are supported:

* ``sentence-transformers`` loads ``BAAI/bge-m3`` locally and reads the real
  vector dimension from the loaded model. No external embedding API is called.
* ``hash`` is a deterministic, offline lexical fallback used for tests and for
  environments that cannot download the multilingual model. It is clearly
  reported as a fallback and must not be presented as a semantic model.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import threading
from collections import Counter
from typing import Any

from app.config import Settings

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)


class EmbeddingUnavailableError(RuntimeError):
    """Raised when the configured embedding provider cannot be used."""


class EmbeddingService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._provider = settings.embedding_provider
        self._model: Any | None = None
        self._dimension: int | None = (
            settings.embedding_dimension if self._provider == "hash" else None
        )
        self._lock = threading.Lock()

    @property
    def provider(self) -> str:
        return self._provider

    @property
    def model_name(self) -> str:
        return (
            self._settings.embedding_model
            if self._provider == "sentence-transformers"
            else "deterministic-hash-embedding-v1"
        )

    @property
    def is_fallback(self) -> bool:
        return self._provider == "hash"

    @property
    def dimension(self) -> int:
        if self._provider == "hash":
            assert self._dimension is not None
            return self._dimension
        return int(self._ensure_model().get_sentence_embedding_dimension())

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import SentenceTransformer
            except Exception as exc:  # pragma: no cover - depends on env
                raise EmbeddingUnavailableError(
                    "sentence-transformers is not installed or cannot be imported. "
                    "Install requirements-embeddings.txt or set "
                    "EMBEDDING_PROVIDER=hash."
                ) from exc
            try:
                logger.info(
                    "loading local embedding model name=%s device=%s",
                    self._settings.embedding_model,
                    self._settings.embedding_device,
                )
                self._model = SentenceTransformer(
                    self._settings.embedding_model,
                    device=self._settings.embedding_device,
                )
            except Exception as exc:  # pragma: no cover - depends on env
                raise EmbeddingUnavailableError(
                    f"Could not load embedding model "
                    f"{self._settings.embedding_model!r}: {exc}"
                ) from exc
            return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self._provider == "hash":
            return [self._hash_embed(text, self.dimension) for text in texts]

        model = self._ensure_model()
        try:
            vectors = model.encode(
                texts,
                batch_size=self._settings.embedding_batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        except Exception as exc:  # pragma: no cover - depends on env
            raise EmbeddingUnavailableError(f"Embedding generation failed: {exc}") from exc

        result: list[list[float]] = []
        for vector in vectors:
            if hasattr(vector, "tolist"):
                vector = vector.tolist()
            result.append([float(value) for value in vector])
        return result

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    @staticmethod
    def _hash_embed(text: str, dimension: int) -> list[float]:
        """Deterministic signed feature hashing (lexical, not semantic)."""
        vector = [0.0] * dimension
        tokens = [token.lower() for token in _TOKEN_RE.findall(text)]
        features: Counter[str] = Counter()
        for token in tokens:
            features[token] += 1.0
            padded = f"_{token}_"
            for index in range(max(1, len(padded) - 2)):
                features[padded[index : index + 3]] += 0.35

        for feature, weight in features.items():
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "big") % dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += sign * weight

        norm = math.sqrt(sum(value * value for value in vector))
        if norm <= 0:
            return vector
        return [value / norm for value in vector]
