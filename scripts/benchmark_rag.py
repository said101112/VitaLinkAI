#!/usr/bin/env python
"""S2-02: compare real Qdrant retrieval with hash and multilingual BGE-M3.

Only fictional evaluation texts are indexed. By default the collections are
in memory; --live-qdrant creates unique evaluation collections and does not
read, clear, or update the application's normal collection.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" if (ROOT / "backend").is_dir() else ROOT))

from app.config import DEFAULT_CORPUS_DIR, Settings  # noqa: E402
from app.models.enums import DocumentStatus, EmergencyCategory, LanguageCode  # noqa: E402
from app.models.schemas import CorpusDocument  # noqa: E402
from app.services.corpus_service import CorpusService  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.qdrant_service import QdrantService  # noqa: E402
from qdrant_client import QdrantClient  # noqa: E402

FIXTURE = Path(__file__).with_name("rag_eval_cases.json")
VERSION = "1.0"
PROVIDERS = {"hash": "hash", "bge-m3": "sentence-transformers"}
K = 3


@dataclass(frozen=True)
class Query:
    document_id: str
    scenario: EmergencyCategory
    language: LanguageCode
    text: str


def evaluation_data(settings: Settings) -> tuple[list[CorpusDocument], list[Query]]:
    """Use same-language/scenario competitors, not trivial one-document buckets."""
    base = CorpusService(settings).load_documents(Path(__file__).parent / "fixtures" / "s2-02")
    if base.issues or not base.documents:
        raise ValueError("Original demo corpus missing or invalid.")
    documents = list(base.documents)
    queries: list[Query] = []
    case_groups = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for group in case_groups:
        scenario = EmergencyCategory(group["scenario"])
        language = LanguageCode(group["language"])
        for passage, query in group["cases"]:
            document_id = f"DEMO-{1001 + len(queries):04d}"
            documents.append(CorpusDocument(
                document_id=document_id, scenario=scenario, language=language,
                version=VERSION, status=DocumentStatus.APPROVED_DEMO,
                source="Synthetic S2-02 evaluation fixture; not clinical material",
                content=passage,
            ))
            queries.append(Query(document_id, scenario, language, query))
    counts = Counter((q.scenario, q.language) for q in queries)
    expected = {(s, l) for s in (EmergencyCategory.CARDIAC_ARREST, EmergencyCategory.CHOKING, EmergencyCategory.EXTERNAL_BLEEDING, EmergencyCategory.BURN, EmergencyCategory.UNCONSCIOUSNESS, EmergencyCategory.STROKE)
                for l in (LanguageCode.FR, LanguageCode.AR, LanguageCode.DARIJA)}
    if set(counts) != expected or any(n < 2 for n in counts.values()):
        raise ValueError("Every scenario/language needs at least two relevant test documents.")
    if len({d.document_id for d in documents}) != len(documents):
        raise ValueError("Duplicate document IDs in evaluation data.")
    return documents, queries


def decoys(documents: list[CorpusDocument], query: Query) -> list[CorpusDocument]:
    """These exact-query copies must be excluded by four independent filters.

    The records deliberately exist in the isolated evaluation collection only.
    They never go through application corpus ingestion.
    """
    template = next(d for d in documents if d.document_id == query.document_id)
    other_scenario = next(s for s in EmergencyCategory
                          if s not in (query.scenario, EmergencyCategory.UNKNOWN))
    other_language = next(l for l in LanguageCode
                          if l not in (query.language, LanguageCode.UNKNOWN))
    # The separate version contains only a DRAFT record, for a no-hit test.
    return [
        template.model_copy(update={"document_id": "DEMO-9001", "content": query.text,
                                    "status": DocumentStatus.DRAFT}),
        template.model_copy(update={"document_id": "DEMO-9002", "content": query.text,
                                    "version": "99.0", "status": DocumentStatus.DRAFT}),
        template.model_copy(update={"document_id": "DEMO-9003", "content": query.text,
                                    "version": "98.0"}),
        template.model_copy(update={"document_id": "DEMO-9004", "content": query.text,
                                    "scenario": other_scenario}),
        template.model_copy(update={"document_id": "DEMO-9005", "content": query.text,
                                    "language": other_language}),
    ]


def metrics(rows: list[dict]) -> dict:
    ranks = [r["rank"] for r in rows]
    durations = [r["latency_ms"] for r in rows]
    return {
        "queries": len(rows),
        "top1_accuracy": round(sum(rank == 1 for rank in ranks) / len(rows), 4),
        "recall_at_3": round(sum(rank is not None for rank in ranks) / len(rows), 4),
        "mrr_at_3": round(sum(1 / rank if rank else 0 for rank in ranks) / len(rows), 4),
        "median_latency_ms": round(statistics.median(durations), 2),
        "filter_violations": sum(r["filter_violations"] for r in rows),
    }


def evaluate(provider: str, settings: Settings, documents: list[CorpusDocument],
             queries: list[Query], live_qdrant: bool) -> dict:
    collection = f"vitallink_s2_02_{provider.replace('-', '_')}_{uuid.uuid4().hex[:10]}"
    # Always use new isolated collections, even when using a running Qdrant server.
    cfg = settings.model_copy(update={
        "embedding_provider": PROVIDERS[provider],
        "embedding_model": "BAAI/bge-m3",
        "qdrant_collection": collection,
        "corpus_version": VERSION,
        "retrieval_score_threshold": 0.0,
    })
    embeddings = EmbeddingService(cfg)
    client = (QdrantClient(url=cfg.qdrant_url, api_key=cfg.qdrant_api_key,
                           timeout=cfg.qdrant_timeout_seconds)
              if live_qdrant else QdrantClient(":memory:"))
    service = QdrantService(cfg, client=client)
    try:
        start = time.perf_counter()
        dimension = embeddings.dimension
        # Include the first warm-up call in the model preparation time.
        embeddings.embed_query("synthetic model warmup")
        prepare_ms = (time.perf_counter() - start) * 1000
        start = time.perf_counter()
        service.ensure_collection(dimension)
        service.upsert_documents(documents, embeddings.embed_texts([d.content for d in documents]))
        index_ms = (time.perf_counter() - start) * 1000

        rows = []
        for q in queries:
            start = time.perf_counter()
            vector = embeddings.embed_query(q.text)
            hit_list = service.search(vector, q.scenario, q.language, VERSION, limit=K)
            latency = (time.perf_counter() - start) * 1000
            violations = sum(
                hit.document.scenario is not q.scenario
                or hit.document.language is not q.language
                or hit.document.status is not DocumentStatus.APPROVED_DEMO
                or hit.document.version != VERSION
                for hit in hit_list
            )
            ids = [h.document.document_id for h in hit_list]
            rows.append({
                "expected_id": q.document_id, "language": q.language.value,
                "scenario": q.scenario.value, "retrieved_ids": ids,
                "rank": ids.index(q.document_id) + 1 if q.document_id in ids else None,
                "latency_ms": round(latency, 3),
                "filter_violations": violations,
            })

        # Insert guardrail decoys only AFTER evaluating ranking, because a
        # wrong-language/scenario record for the anchor can be valid for other
        # queries. Never let these decoys bias the retrieval benchmark.
        anchor = queries[0]
        guards = decoys(documents, anchor)
        service.upsert_documents(guards, embeddings.embed_texts([d.content for d in guards]))
        vector = embeddings.embed_query(anchor.text)
        anchor_results = service.search(vector, anchor.scenario, anchor.language,
                                        VERSION, limit=20)
        # This is the only query for which *all* five decoys are wrong.
        leaked = sorted({h.document.document_id for h in anchor_results}
                        & {d.document_id for d in guards})
        draft_only = service.search(vector, anchor.scenario, anchor.language, "99.0", limit=K)
        missing = service.search(vector, anchor.scenario, anchor.language, "97.0", limit=K)
        return {
            "provider": provider, "model": embeddings.model_name,
            "dimension": dimension, "device": cfg.embedding_device if provider == "bge-m3" else "cpu",
            "collection": collection, "qdrant_mode": "live" if live_qdrant else "in-memory",
            "approved_corpus_count": len(documents), "synthetic_filter_decoys": len(guards),
            "prepare_ms": round(prepare_ms, 2), "index_ms": round(index_ms, 2),
            "overall": metrics(rows),
            "by_language": {lang.value: metrics([r for r in rows if r["language"] == lang.value])
                            for lang in (LanguageCode.FR, LanguageCode.AR, LanguageCode.DARIJA)},
            "guardrails": {"anchor_approved_hits": len(anchor_results),
                           "anchor_decoy_ids_returned": leaked,
                           "draft_only_version_empty": not draft_only,
                           "missing_version_empty": not missing},
            "queries": rows,
        }
    finally:
        client.close()


def guardrails_passed(result: dict) -> bool:
    g = result["guardrails"]
    return (not result["overall"]["filter_violations"]
            and g["anchor_approved_hits"] > 0
            and not g["anchor_decoy_ids_returned"]
            and g["draft_only_version_empty"] and g["missing_version_empty"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["both", *PROVIDERS], default="both")
    parser.add_argument("--live-qdrant", action="store_true",
                        help="Use the configured Qdrant URL, leaving unique benchmark collections.")
    parser.add_argument("--output", type=Path, help="Write a UTF-8 JSON result to this path.")
    args = parser.parse_args()
    settings = Settings()
    # The evaluation is tied to the original 1.0 demo corpus bundled in source.
    documents, queries = evaluation_data(settings)
    providers = list(PROVIDERS) if args.provider == "both" else [args.provider]
    report = {"purpose": "S2-02 synthetic retrieval evaluation; not clinical validation",
              "k": K, "query_count": len(queries), "runs": [], "errors": []}
    for provider in providers:
        try:
            result = evaluate(provider, settings, documents, queries, args.live_qdrant)
            report["runs"].append(result)
            print(f"{provider}: {json.dumps(result['overall'], ensure_ascii=False)}", file=sys.stderr)
        except Exception as exc:
            report["errors"].append({"provider": provider, "error": f"{type(exc).__name__}: {exc}"})
            print(f"{provider}: FAILED ({type(exc).__name__})", file=sys.stderr)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 1 if report["errors"] or any(not guardrails_passed(r) for r in report["runs"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
