"""S2-02 tests: actual hash retrieval in an isolated in-memory Qdrant."""
from collections import Counter

import httpx

from app.config import Settings
from scripts import benchmark_rag, check_rag_stack


def test_eval_fixture_has_competing_records_per_language_and_scenario():
    documents, queries = benchmark_rag.evaluation_data(Settings())
    assert len(queries) == 36
    assert len(documents) == 54
    assert all(n == 2 for n in Counter((q.scenario, q.language) for q in queries).values())


def test_hash_benchmark_uses_real_search_and_strict_filters():
    settings = Settings()
    documents, queries = benchmark_rag.evaluation_data(settings)
    result = benchmark_rag.evaluate("hash", settings, documents, queries, False)
    assert result["overall"]["queries"] == 36
    assert result["collection"].startswith("vitallink_s2_02_hash_")
    assert result["collection"] != settings.qdrant_collection
    assert benchmark_rag.guardrails_passed(result)
    assert 0 <= result["overall"]["top1_accuracy"] <= 1
    assert result["overall"]["recall_at_3"] >= result["overall"]["top1_accuracy"]
    assert result["by_language"].keys() == {"FR", "AR", "DARIJA"}


def test_metrics_penalize_missing_results():
    result = benchmark_rag.metrics([
        {"rank": 1, "latency_ms": 3, "filter_violations": 0},
        {"rank": 2, "latency_ms": 5, "filter_violations": 0},
        {"rank": None, "latency_ms": 4, "filter_violations": 0},
    ])
    assert result["top1_accuracy"] == 0.3333
    assert result["recall_at_3"] == 0.6667
    assert result["mrr_at_3"] == 0.5
    assert result["median_latency_ms"] == 4


def test_stack_check_rejects_degraded_ollama():
    def handler(request):
        assert request.url.path == "/api/health"
        return httpx.Response(200, json={"status": "degraded",
            "services": {"api": "available", "ollama": "model_missing", "qdrant": "available"},
            "ollama_model": "qwen2.5:3b", "collection": "eval"})
    with httpx.Client(base_url="http://local/api/", transport=httpx.MockTransport(handler)) as client:
        data = check_rag_stack.run_check(client, "qwen2.5:3b", "eval")
    assert not data["passed"]
    assert not data["cases"]


def test_stack_check_does_not_treat_fallback_as_real_inference():
    def handler(request):
        path = request.url.path
        if path == "/api/health":
            return httpx.Response(200, json={"status": "healthy",
                "services": {"api": "available", "ollama": "available", "qdrant": "available"},
                "ollama_model": "qwen2.5:3b", "collection": "eval"})
        if path == "/api/sessions":
            return httpx.Response(201, json={"session_id": "demo"})
        if path == "/api/sessions/demo/messages":
            return httpx.Response(200, json={"source_type": "FALLBACK",
                "classification_source": "HEURISTIC_FALLBACK", "document": None,
                "classification": {"category": "UNKNOWN"}, "language": "FR"})
        if request.method == "DELETE":
            return httpx.Response(204)
        raise AssertionError(path)
    with httpx.Client(base_url="http://local/api/", transport=httpx.MockTransport(handler)) as client:
        data = check_rag_stack.run_check(client, "qwen2.5:3b", "eval")
    assert data["health_passed"]
    assert len(data["cases"]) == 3
    assert not data["passed"]
