#!/usr/bin/env python
"""Validate and index the synthetic demonstration corpus into Qdrant."""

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
from app.services.corpus_service import CorpusService  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.qdrant_service import QdrantService  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-index documents that already exist (duplicate prevention is bypassed).",
    )
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Recreate the Qdrant collection before indexing.",
    )
    parser.add_argument(
        "--corpus-dir",
        type=Path,
        default=None,
        help="Override the demo corpus directory.",
    )
    args = parser.parse_args()

    settings = get_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings)
    corpus = CorpusService(settings)

    try:
        dimension = embeddings.dimension
        qdrant.ensure_collection(dimension, recreate=args.recreate)
    except Exception as exc:
        print(f"ERROR: could not initialize Qdrant: {exc}", file=sys.stderr)
        return 1

    load_result = corpus.load_documents(args.corpus_dir)
    print(f"Corpus directory : {args.corpus_dir or settings.corpus_path}")
    print(f"Loaded            : {len(load_result.documents)} approved document(s)")
    if load_result.issues:
        print(f"Rejected/ignored  : {len(load_result.issues)}")
        for issue in load_result.issues:
            print(f"  - {issue.file}: {issue.error}")

    try:
        report = corpus.ingest(
            load_result.documents,
            embeddings,
            qdrant,
            force=args.force,
            rejected=len(load_result.issues),
            issues=load_result.issues,
        )
    except Exception as exc:
        print(f"ERROR: ingestion failed: {exc}", file=sys.stderr)
        return 1

    print(f"Indexed           : {report.indexed}")
    print(f"Skipped duplicates: {report.skipped_duplicates}")
    print(f"Rejected          : {report.rejected}")
    print(f"Total stored      : {len(qdrant.list_documents())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
