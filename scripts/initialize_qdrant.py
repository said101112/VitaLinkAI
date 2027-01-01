#!/usr/bin/env python
"""Initialize the Qdrant collection using the embedding provider's real size."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_BACKEND_DIR = PROJECT_ROOT / "backend"
if not (_BACKEND_DIR / "app").is_dir():
    _BACKEND_DIR = PROJECT_ROOT
sys.path.insert(0, str(_BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.qdrant_service import QdrantService  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Delete and recreate the collection (all indexed vectors are lost).",
    )
    args = parser.parse_args()

    settings = get_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings)

    print(f"Qdrant URL       : {settings.qdrant_url}")
    print(f"Collection       : {settings.qdrant_collection}")
    print(f"Embedding provider: {embeddings.provider}")
    print(f"Embedding model  : {embeddings.model_name}")

    try:
        dimension = embeddings.dimension
        print(f"Vector dimension : {dimension}")
        collection = qdrant.ensure_collection(dimension, recreate=args.recreate)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Collection ready : {collection}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
