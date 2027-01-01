#!/usr/bin/env python
"""S2-03 voice benchmark: local STT/TTS latency and transcription quality.

Two modes:

1. **Engines** (default, no server needed): measures
   - Whisper model load time (cold start) and transcription latency, real-time
     factor and character error rate (CER) on the fictitious samples in
     ``backend/app/data/voice_samples/samples.json``;
   - TTS latency on the fixed answers (clarification message + one approved
     demo document per language).

   Without real recordings (``--audio-dir``), test audio is *synthesized* with
   the local TTS engine. This makes the run reproducible but optimistic:
   synthetic speech is cleaner than a real microphone. Record your own
   fictitious clips as ``<sample id>.webm|.wav|.ogg`` for realistic numbers.

2. **End-to-end** (``--api-url``): voice → text → demo answer → audio through a
   running stack, timing each HTTP stage.

Examples::

    python scripts/benchmark_voice.py --tts-provider piper --whisper-models tiny,base,small
    python scripts/benchmark_voice.py --audio-dir recordings/ --output docs/voice_benchmark.json
    python scripts/benchmark_voice.py --api-url http://localhost:8080/api --e2e-only
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.core import messages  # noqa: E402
from app.models.enums import LanguageCode  # noqa: E402
from app.services.corpus_service import CorpusService  # noqa: E402
from app.services.stt_service import SpeechToTextService  # noqa: E402
from app.services.tts_service import TextToSpeechService  # noqa: E402

SAMPLES_PATH = BACKEND_DIR / "app" / "data" / "voice_samples" / "samples.json"
AUDIO_EXTENSIONS = (".wav", ".webm", ".ogg", ".mp3", ".m4a")


# ------------------------------------------------------------------ helpers


def normalize_for_cer(text: str) -> str:
    """Lowercase, strip punctuation and Arabic diacritics (harakat)."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    kept = []
    for char in decomposed:
        category = unicodedata.category(char)
        if category.startswith("M") or category.startswith("P"):
            continue
        kept.append(char)
    # Common Arabic orthographic variants.
    cleaned = "".join(kept).translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي"}))
    return " ".join(cleaned.split())


def levenshtein(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        for j, char_b in enumerate(b, start=1):
            current.append(
                min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (char_a != char_b))
            )
        previous = current
    return previous[-1]


def cer(reference: str, hypothesis: str) -> float:
    ref = normalize_for_cer(reference)
    hyp = normalize_for_cer(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return round(levenshtein(ref, hyp) / len(ref), 3)


def median(values: list[float]) -> float:
    return round(statistics.median(values), 1) if values else 0.0


def load_samples(only: set[str] | None) -> list[dict[str, Any]]:
    samples = json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))["samples"]
    if only:
        samples = [s for s in samples if s["language"] in only]
    return samples


def find_recording(audio_dir: Path | None, sample_id: str) -> Path | None:
    if audio_dir is None:
        return None
    for extension in AUDIO_EXTENSIONS:
        candidate = audio_dir / f"{sample_id}{extension}"
        if candidate.exists():
            return candidate
    return None


def make_settings(args: argparse.Namespace, whisper_model: str | None = None) -> Settings:
    overrides: dict[str, Any] = {
        "_env_file": None,
        "voice_tts_provider": args.tts_provider,
        "whisper_device": args.device,
        "whisper_compute_type": args.compute_type,
        "whisper_beam_size": args.beam_size,
    }
    if args.voices_dir:
        overrides["piper_voices_dir"] = args.voices_dir
    if whisper_model:
        overrides["whisper_model"] = whisper_model
    return Settings(**overrides)


# ------------------------------------------------------------------ benches


def bench_tts(args: argparse.Namespace) -> list[dict[str, Any]]:
    settings = make_settings(args)
    corpus = CorpusService(settings)
    documents = corpus.load_documents().documents
    tts = TextToSpeechService(
        settings, document_loader=lambda: [d.content for d in documents]
    )
    if not tts.is_available():
        print(f"[tts] provider '{args.tts_provider}' unavailable, skipped", file=sys.stderr)
        return []

    rows: list[dict[str, Any]] = []
    for language in (LanguageCode.FR, LanguageCode.AR, LanguageCode.DARIJA, LanguageCode.EN):
        texts = {"clarification": messages.CLARIFICATION_MESSAGE[language]}
        document = next((d for d in documents if d.language is language), None)
        if document is not None:
            header = messages.DEMO_CONTENT_HEADER[language]
            footer = messages.DEMO_CONTENT_FOOTER[language]
            texts[f"document:{document.document_id}"] = f"{header}\n\n{document.content}\n\n{footer}"
        for kind, text in texts.items():
            latencies: list[float] = []
            result = None
            for _ in range(args.runs):
                started = time.perf_counter()
                result = tts.synthesize(text, language)
                latencies.append((time.perf_counter() - started) * 1000)
            assert result is not None
            rows.append(
                {
                    "language": language.value,
                    "text": kind,
                    "characters": len(text),
                    "voice": result.voice,
                    "first_ms": round(latencies[0], 1),
                    "median_ms": median(latencies),
                    "audio_seconds": result.audio_duration_seconds,
                    "rtf": (
                        round(median(latencies) / 1000 / result.audio_duration_seconds, 3)
                        if result.audio_duration_seconds
                        else None
                    ),
                }
            )
            print(f"[tts] {language.value:<6} {kind:<28} {rows[-1]['median_ms']:>8} ms")
    return rows


def prepare_audio(
    args: argparse.Namespace, samples: list[dict[str, Any]]
) -> dict[str, tuple[bytes, str]]:
    """Real recordings when available, else audio synthesized by the TTS engine."""
    audio: dict[str, tuple[bytes, str]] = {}
    tts = TextToSpeechService(make_settings(args))
    for sample in samples:
        recording = find_recording(args.audio_dir, sample["id"])
        if recording is not None:
            audio[sample["id"]] = (recording.read_bytes(), "recording")
            continue
        if not tts.is_available():
            continue
        lang = "fr" if sample["language"] == "FR" else "ar"
        # Benchmark-only: the engine is called directly to *produce test audio*
        # from fictitious samples. The user-facing API keeps the allowlist.
        wav, voice = tts._run_engine(sample["text"], lang)  # noqa: SLF001
        audio[sample["id"]] = (wav, f"synthetic:{voice}")
    return audio


def bench_stt(args: argparse.Namespace, samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    audio = prepare_audio(args, samples)
    if not audio:
        print("[stt] no audio available (no recordings and no TTS engine), skipped", file=sys.stderr)
        return []
    results: list[dict[str, Any]] = []
    for model_name in args.whisper_models:
        stt = SpeechToTextService(make_settings(args, model_name))
        started = time.perf_counter()
        stt.warm_up()
        load_ms = round((time.perf_counter() - started) * 1000, 1)
        print(f"[stt] model={model_name} load={load_ms} ms")
        rows = []
        for sample in samples:
            if sample["id"] not in audio:
                continue
            payload, source = audio[sample["id"]]
            latencies: list[float] = []
            transcript = None
            for _ in range(args.runs):
                transcript = stt.transcribe(payload, LanguageCode(sample["language"]))
                latencies.append(transcript.transcription_ms)
            assert transcript is not None
            row = {
                "id": sample["id"],
                "language": sample["language"],
                "source": source,
                "audio_seconds": transcript.audio_duration_seconds,
                "first_ms": round(latencies[0], 1),
                "median_ms": median(latencies),
                "rtf": round(median(latencies) / 1000 / transcript.audio_duration_seconds, 3)
                if transcript.audio_duration_seconds
                else None,
                "cer": cer(sample["text"], transcript.text),
                "low_confidence": transcript.low_confidence,
                "reference": sample["text"],
                "transcript": transcript.text,
            }
            rows.append(row)
            print(
                f"[stt] {model_name:<6} {sample['id']:<10} {row['median_ms']:>8} ms "
                f"rtf={row['rtf']} cer={row['cer']}"
            )
        results.append({"model": model_name, "load_ms": load_ms, "samples": rows})
    return results


def bench_e2e(args: argparse.Namespace, samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import httpx

    audio = prepare_audio(args, samples)
    rows = []
    with httpx.Client(base_url=args.api_url.rstrip("/"), timeout=300) as client:
        for sample in samples:
            if sample["id"] not in audio:
                continue
            payload, source = audio[sample["id"]]
            timings: dict[str, float] = {}

            started = time.perf_counter()
            transcribed = client.post(
                "/voice/transcribe",
                files={"audio": (f"{sample['id']}.wav", payload, "audio/wav")},
                data={"language": sample["language"]},
            )
            timings["stt_ms"] = round((time.perf_counter() - started) * 1000, 1)
            transcribed.raise_for_status()
            text = transcribed.json()["text"]  # the benchmark "confirms" as-is

            session_id = client.post(
                "/sessions", json={"preferred_language": sample["language"]}
            ).json()["session_id"]
            started = time.perf_counter()
            answer = client.post(
                f"/sessions/{session_id}/messages",
                json={"content": text, "preferred_language": sample["language"]},
            )
            timings["chat_ms"] = round((time.perf_counter() - started) * 1000, 1)
            answer.raise_for_status()
            body = answer.json()

            started = time.perf_counter()
            spoken = client.post(
                "/voice/synthesize",
                json={"text": body["assistant_message"], "language": body["language"]},
            )
            timings["tts_ms"] = round((time.perf_counter() - started) * 1000, 1)
            tts_ok = spoken.status_code == 200

            rows.append(
                {
                    "id": sample["id"],
                    "source": source,
                    "transcript": text,
                    "cer": cer(sample["text"], text),
                    "category": body["classification"]["category"],
                    "expected_category": sample.get("expected_category"),
                    "response_source": body["source_type"],
                    "tts_status": spoken.status_code,
                    "tts_audio_bytes": len(spoken.content) if tts_ok else 0,
                    **timings,
                    "total_ms": round(sum(timings.values()), 1),
                }
            )
            print(
                f"[e2e] {sample['id']:<10} stt={timings['stt_ms']} chat={timings['chat_ms']} "
                f"tts={timings['tts_ms']} -> {body['source_type']}/{body['classification']['category']}"
            )
    return rows


# --------------------------------------------------------------------- main


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--whisper-models", default="base", help="comma list: tiny,base,small,medium")
    parser.add_argument("--tts-provider", default="espeak", choices=["espeak", "piper"])
    parser.add_argument("--voices-dir", default=None, help="Piper voices directory")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--beam-size", type=int, default=1)
    parser.add_argument("--runs", type=int, default=3, help="repetitions per sample")
    parser.add_argument("--languages", default=None, help="comma list: FR,AR,DARIJA")
    parser.add_argument("--audio-dir", type=Path, default=None, help="real fictitious recordings")
    parser.add_argument("--api-url", default=None, help="run end-to-end through this API")
    parser.add_argument("--e2e-only", action="store_true")
    parser.add_argument("--output", type=Path, default=None, help="write JSON report")
    args = parser.parse_args()
    args.whisper_models = [m.strip() for m in args.whisper_models.split(",") if m.strip()]
    only = {l.strip().upper() for l in args.languages.split(",")} if args.languages else None
    samples = load_samples(only)

    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "machine": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "python": platform.python_version(),
        },
        "config": {
            "device": args.device,
            "compute_type": args.compute_type,
            "beam_size": args.beam_size,
            "runs": args.runs,
            "tts_provider": args.tts_provider,
            "audio": "recordings" if args.audio_dir else "synthetic (local TTS)",
        },
    }
    if not args.e2e_only:
        report["tts"] = bench_tts(args)
        report["stt"] = bench_stt(args, samples)
    if args.api_url:
        report["e2e"] = bench_e2e(args, samples)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"report written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
