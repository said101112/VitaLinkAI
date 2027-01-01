#!/usr/bin/env python
"""S2-02 live Docker smoke test with fictional multilingual queries.

Unlike an API liveness check, this test requires real Ollama classification
(not heuristic fallback) and a retrieved approved demonstration document.
"""
from __future__ import annotations

import argparse
import json
import sys
import statistics
import time
from pathlib import Path

import httpx

CASES = Path(__file__).with_name("rag_eval_cases.json")
FINAL_CASES = Path(__file__).with_name("final_demo_cases.json")


def run_check(client: httpx.Client, expected_model: str, expected_collection: str,
              all_cases: bool = False, version: str = "2.0") -> dict:
    health_response = client.get("health")
    health_response.raise_for_status()
    health = health_response.json()
    services = health.get("services", {})
    healthy = (health.get("status") == "healthy"
               and all(services.get(s) == "available" for s in ("api", "ollama", "qdrant"))
               and health.get("ollama_model") == expected_model
               and health.get("collection") == expected_collection)
    groups = json.loads((FINAL_CASES if version == "2.0" else CASES).read_text(encoding="utf-8"))
    if not all_cases:
        # A single representative scenario in every supported language.
        groups = [g for g in groups if g["scenario"] == "EXTERNAL_BLEEDING"]
    rows = []
    if healthy:
        for group in groups:
            cases = group["cases"] if all_cases else group["cases"][:1]
            for _, text in cases:
                sid = None
                start = time.perf_counter()
                try:
                    created = client.post("sessions", json={"preferred_language": group["language"]})
                    created.raise_for_status()
                    sid = created.json()["session_id"]
                    response = client.post(f"sessions/{sid}/messages", json={
                        "content": text, "preferred_language": group["language"],
                    })
                    response.raise_for_status()
                    body = response.json()
                    doc = body.get("document") or {}
                    category_correct = body.get("classification", {}).get("category") == group["scenario"]
                    language_correct = body.get("language") == group["language"]
                    llm = body.get("classification_source") == "LLM"
                    retrieved = body.get("source_type") == "RETRIEVED_DEMO"
                    document_correct = (
                        doc.get("status") == "APPROVED_DEMO"
                        and doc.get("scenario") == group["scenario"]
                        and doc.get("language") == group["language"]
                        and doc.get("version") == version
                    )
                    rows.append({
                        "language": group["language"], "expected_category": group["scenario"],
                        "actual_category": body.get("classification", {}).get("category"),
                        "actual_language": body.get("language"), "source": body.get("source_type"),
                        "classification_source": body.get("classification_source"),
                        "ms": round((time.perf_counter() - start) * 1000, 2),
                        "passed": category_correct and language_correct and llm and retrieved and document_correct,
                    })
                except (httpx.HTTPError, KeyError, ValueError) as exc:
                    rows.append({"language": group["language"],
                                 "expected_category": group["scenario"],
                                 "passed": False, "error": type(exc).__name__})
                finally:
                    if sid is not None:
                        try:
                            client.delete(f"sessions/{sid}")
                        except httpx.HTTPError:
                            pass  # sessions also expire at the configured TTL
    by_language = {}
    for language in sorted({r["language"] for r in rows}):
        group = [r for r in rows if r["language"] == language]
        by_language[language] = {
            "passed": sum(r["passed"] for r in group),
            "correct_category": sum(r.get("actual_category") == r["expected_category"] for r in group),
            "total": len(group),
        }
    latencies = [r["ms"] for r in rows if "ms" in r]
    summary = {
        "passed": sum(r["passed"] for r in rows),
        "correct_category": sum(r.get("actual_category") == r["expected_category"] for r in rows),
        "total": len(rows),
        "median_latency_ms": round(statistics.median(latencies), 2) if latencies else None,
        "by_language": by_language,
    }
    return {"health": health, "health_passed": healthy, "summary": summary, "cases": rows,
            "passed": healthy and bool(rows) and all(r["passed"] for r in rows)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--model", default="qwen2.5:7b")
    parser.add_argument("--collection", default="emergency_demo_corpus_final_bge_m3")
    parser.add_argument("--version", default="2.0")
    parser.add_argument("--all-cases", action="store_true", help="Run all fictional scenario/language messages.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        with httpx.Client(base_url=args.api_url.rstrip("/") + "/", timeout=120) as client:
            report = run_check(client, args.model, args.collection, args.all_cases, args.version)
    except (httpx.HTTPError, ValueError) as exc:
        report = {"passed": False, "error": f"{type(exc).__name__}: {exc}"}
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
