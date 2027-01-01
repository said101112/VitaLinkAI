#!/usr/bin/env python
"""Build the official-reference JSONL corpus from PDFs and index it in Qdrant."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_BACKEND_DIR = PROJECT_ROOT / "backend"
if not (_BACKEND_DIR / "app").is_dir():
    _BACKEND_DIR = PROJECT_ROOT
sys.path.insert(0, str(_BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.services.corpus_service import CorpusService  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.pdf_corpus_service import build_reference_documents  # noqa: E402
from app.services.qdrant_service import QdrantService  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pdf-dir",
        type=Path,
        default=None,
        help="Root directory containing ifrc/, erc/ and morocco/ PDFs.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output JSONL path (default: reference_corpus/reference_corpus.jsonl).",
    )
    parser.add_argument(
        "--no-index",
        action="store_true",
        help="Only generate the JSONL file; do not connect to Qdrant.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-index reference documents that already exist in Qdrant.",
    )
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Recreate the Qdrant collection before indexing.",
    )
    args = parser.parse_args()

    settings = get_settings()
    pdf_root = (args.pdf_dir or settings.pdf_references_path).expanduser().resolve()
    output_path = (
        args.output or (settings.reference_corpus_path / "reference_corpus.jsonl")
    ).expanduser().resolve()

    try:
        documents = build_reference_documents(
            pdf_root, version=settings.corpus_version
        )
    except Exception as exc:
        print(f"ERROR: PDF corpus generation failed: {exc}", file=sys.stderr)
        return 1
    if not documents:
        print(f"ERROR: no reference excerpts extracted from {pdf_root}", file=sys.stderr)
        return 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as handle:
        for document in documents:
            handle.write(
                json.dumps(document.model_dump(mode="json"), ensure_ascii=False) + "\n"
            )

    print(f"PDF root          : {pdf_root}")
    print(f"Output JSONL      : {output_path}")
    print(f"Generated excerpts: {len(documents)}")
    by_language = Counter(document.language.value for document in documents)
    by_scenario = Counter(document.scenario.value for document in documents)
    print("By language       : " + ", ".join(f"{key}={value}" for key, value in sorted(by_language.items())))
    print("By scenario       : " + ", ".join(f"{key}={value}" for key, value in sorted(by_scenario.items())))
    print(f"Max content length: {max(len(document.content) for document in documents)}")

    if args.no_index:
        return 0

    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings)
    corpus = CorpusService(settings)
    try:
        qdrant.ensure_collection(embeddings.dimension, recreate=args.recreate)
    except Exception as exc:
        print(f"ERROR: could not initialize Qdrant: {exc}", file=sys.stderr)
        return 1

    load_result = corpus.load_documents(output_path.parent)
    print(f"Loaded approved   : {len(load_result.documents)}")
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
