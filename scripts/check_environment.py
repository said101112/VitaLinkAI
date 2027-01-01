#!/usr/bin/env python
"""Human-readable environment diagnostics for Sprint 1."""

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
from app.services.container import build_llm_service  # noqa: E402
from app.services.corpus_service import CorpusService  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.llm_provider import LLMHealth  # noqa: E402
from app.services.qdrant_service import QdrantService  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if the LLM provider/model or Qdrant are unavailable.",
    )
    parser.add_argument(
        "--load-embeddings",
        action="store_true",
        help="Load the configured embedding model to verify its dimension.",
    )
    args = parser.parse_args()

    settings = get_settings()
    failures: list[str] = []
    warnings: list[str] = []

    print("== Python / packages ==")
    print(f"Python: {sys.version.split()[0]}")
    if sys.version_info < (3, 11):
        warnings.append("Python 3.11+ is recommended (Docker image uses 3.11).")
    for module_name in ("fastapi", "pydantic", "httpx", "uvicorn", "qdrant_client"):
        try:
            __import__(module_name)
            print(f"{module_name}: OK")
        except Exception as exc:
            failures.append(f"Missing module {module_name}: {exc}")
            print(f"{module_name}: MISSING ({exc})")

    print("\n== Configuration ==")
    print(f"Environment      : {settings.environment}")
    print(f"LLM provider     : {settings.llm_provider}")
    print(f"LLM model        : {settings.effective_llm_model or '(not configured)'}")
    if settings.llm_provider == "ollama":
        print(f"Ollama URL       : {settings.ollama_base_url}")
        print(f"Ollama alt model : {settings.ollama_alt_model}")
    else:
        print(f"LLM base URL     : {settings.effective_llm_base_url}")
        print(
            "API key          : "
            + ("configured" if settings.effective_llm_api_key else "MISSING")
        )
    print(f"Qdrant URL       : {settings.qdrant_url}")
    print(f"Collection       : {settings.qdrant_collection}")
    print(f"Embedding        : {settings.embedding_provider} / {settings.embedding_model}")

    print("\n== Demo corpus ==")
    corpus = CorpusService(settings)
    load_result = corpus.load_documents()
    print(f"Approved documents: {len(load_result.documents)}")
    if load_result.issues:
        print("Issues:")
        for issue in load_result.issues:
            print(f"  - {issue.file}: {issue.error}")
    if not load_result.documents:
        failures.append("The demo corpus contains no approved document.")

    print("\n== Embeddings ==")
    embeddings = EmbeddingService(settings)
    if args.load_embeddings or embeddings.provider == "hash":
        try:
            print(f"Provider: {embeddings.provider} / {embeddings.model_name}")
            print(f"Dimension: {embeddings.dimension}")
            embeddings.embed_query("environment check")
            print("Embedding generation: OK")
        except Exception as exc:
            failures.append(f"Embedding provider unavailable: {exc}")
            print(f"Embedding generation: FAILED ({exc})")
    else:
        warnings.append(
            "sentence-transformers loading skipped; run with --load-embeddings."
        )
        print("Embedding generation: SKIPPED (use --load-embeddings)")

    print(f"\n== LLM ({settings.llm_provider}) ==")
    health = _check_llm(settings)
    if health.available:
        target = (
            settings.ollama_base_url
            if settings.llm_provider == "ollama"
            else settings.effective_llm_base_url
        )
        print(f"Provider at {target}: available")
        print(
            f"Model {settings.effective_llm_model!r}: "
            f"{'available' if health.model_available else 'missing'}"
        )
        if not health.model_available:
            if settings.llm_provider == "ollama":
                warnings.append(
                    f"Run: ollama pull {settings.effective_llm_model} "
                    f"(or configure OLLAMA_MODEL={settings.ollama_alt_model})"
                )
            else:
                warnings.append(health.detail or "Configured LLM_MODEL is not listed.")
    else:
        print(f"Provider unavailable: {health.detail}")
        warnings.append(
            f"LLM provider {settings.llm_provider!r} unavailable. "
            "The API will use the deterministic fallback."
        )

    print("\n== Qdrant ==")
    qdrant = QdrantService(settings)
    if qdrant.check_health():
        print(f"Server at {settings.qdrant_url}: available")
        try:
            print(f"Collection {settings.qdrant_collection!r} exists: "
                  f"{qdrant.collection_exists()}")
        except Exception as exc:
            warnings.append(f"Could not verify Qdrant collection: {exc}")
    else:
        warnings.append(
            "Qdrant unavailable. Retrieval will return the safe fallback."
        )
        print(f"Server at {settings.qdrant_url}: unavailable")

    print("\n== Summary ==")
    for warning in warnings:
        print(f"WARNING: {warning}")
    for failure in failures:
        print(f"FAILURE: {failure}")
    if not failures and not warnings:
        print("Environment looks fully ready.")
    if failures:
        return 1
    if args.strict and warnings:
        return 1
    return 0


def _check_llm(settings) -> LLMHealth:
    import asyncio

    service = build_llm_service(settings)

    async def _run():
        try:
            return await service.check_health()
        finally:
            try:
                await service.close()
            except Exception:
                pass

    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
