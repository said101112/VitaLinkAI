"""Voice channel (S2-03): STT proposal, TTS allowlist, degraded modes.

The Whisper model and the TTS engine are replaced by fakes so the suite runs
offline and without the optional voice dependencies.
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass
from typing import Any

import pytest

from app.core import messages
from app.models.enums import LanguageCode
from app.services.stt_service import SpeechToTextService, map_detected_language
from app.services.tts_service import (
    TextToSpeechService,
    build_allowlist,
    voice_language,
)

# Fictitious demo utterances (no real patient data).
FICTITIOUS_TRANSCRIPTS = {
    "fr": "Une personne saigne beaucoup au bras après une chute.",
    "ar": "شخص ينزف بشدة من ذراعه بعد السقوط.",
    "darija": "واحد الراجل كيسيل ليه الدم بزاف من يدو.",
}


@dataclass
class FakeSegment:
    start: float
    end: float
    text: str
    avg_logprob: float = -0.2
    no_speech_prob: float = 0.01


@dataclass
class FakeInfo:
    language: str
    language_probability: float
    duration: float


class FakeWhisper:
    def __init__(
        self,
        text: str = FICTITIOUS_TRANSCRIPTS["fr"],
        language: str = "fr",
        duration: float = 3.0,
        avg_logprob: float = -0.2,
        error: Exception | None = None,
    ) -> None:
        self.text = text
        self.language = language
        self.duration = duration
        self.avg_logprob = avg_logprob
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def transcribe(self, audio: Any, **kwargs: Any):
        self.calls.append({"bytes": audio.getvalue(), **kwargs})
        if self.error is not None:
            raise self.error
        segments = iter(
            [FakeSegment(0.0, self.duration, f" {self.text} ", self.avg_logprob)]
            if self.text
            else []
        )
        return segments, FakeInfo(self.language, 0.97, self.duration)


def fake_wav(seconds: float = 0.5, rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x00\x00" * int(seconds * rate))
    return buffer.getvalue()


class FakeEngine:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def __call__(self, text: str, lang: str) -> tuple[bytes, str]:
        self.calls.append((text, lang))
        return fake_wav(1.0), f"fake:{lang}"


@pytest.fixture
def voice_client(build_client, make_settings):
    def _build(whisper: FakeWhisper | None = None, engine: Any = "default", **overrides):
        settings = make_settings(**overrides)
        client, container = build_client(settings=settings)
        container.stt = SpeechToTextService(settings, model=whisper or FakeWhisper())
        active_engine = FakeEngine() if engine == "default" else engine
        container.tts = TextToSpeechService(
            settings,
            document_loader=container._approved_document_contents,
            engine=active_engine,
        )
        return client, container, active_engine

    return _build


# --------------------------------------------------------------------- STT


def test_transcribe_returns_proposal_requiring_confirmation(voice_client):
    whisper = FakeWhisper()
    client, _, _ = voice_client(whisper=whisper)

    response = client.post(
        "/voice/transcribe",
        files={"audio": ("clip.webm", b"fake-audio-bytes", "audio/webm")},
        data={"language": "FR"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["text"] == FICTITIOUS_TRANSCRIPTS["fr"]
    assert body["requires_confirmation"] is True
    assert body["suggested_language"] == "FR"
    assert body["low_confidence"] is False
    assert body["audio_duration_seconds"] == 3.0
    assert body["transcription_ms"] >= 0
    assert whisper.calls[0]["language"] == "fr"
    assert whisper.calls[0]["vad_filter"] is True


@pytest.mark.parametrize(
    ("preferred", "detected", "text", "hint", "suggested"),
    [
        ("AR", "ar", FICTITIOUS_TRANSCRIPTS["ar"], "ar", "AR"),
        ("DARIJA", "ar", FICTITIOUS_TRANSCRIPTS["darija"], "ar", "DARIJA"),
        ("EN", "en", "A person is bleeding from their arm.", "en", "EN"),
        (None, "fr", FICTITIOUS_TRANSCRIPTS["fr"], None, "FR"),
    ],
)
def test_transcribe_language_hints(voice_client, preferred, detected, text, hint, suggested):
    whisper = FakeWhisper(text=text, language=detected)
    client, _, _ = voice_client(whisper=whisper)
    data = {"language": preferred} if preferred else {}

    response = client.post(
        "/voice/transcribe",
        files={"audio": ("clip.webm", b"x" * 100, "audio/webm")},
        data=data,
    )

    assert response.status_code == 200, response.text
    assert response.json()["text"] == text
    assert response.json()["suggested_language"] == suggested
    assert whisper.calls[0]["language"] == hint


def test_transcription_does_not_send_a_chat_message(voice_client):
    """STT must never inject text into the conversation by itself."""
    client, container, _ = voice_client()
    session_id = client.post("/sessions", json={}).json()["session_id"]

    client.post(
        "/voice/transcribe",
        files={"audio": ("clip.webm", b"x" * 100, "audio/webm")},
    )

    summary = client.get(f"/sessions/{session_id}/summary").json()
    assert summary["message_count"] == 0


def test_low_confidence_and_empty_transcripts_are_flagged(voice_client):
    client, _, _ = voice_client(whisper=FakeWhisper(avg_logprob=-1.5))
    body = client.post(
        "/voice/transcribe", files={"audio": ("a.webm", b"x", "audio/webm")}
    ).json()
    assert body["low_confidence"] is True

    client, _, _ = voice_client(whisper=FakeWhisper(text=""))
    body = client.post(
        "/voice/transcribe", files={"audio": ("a.webm", b"x", "audio/webm")}
    ).json()
    assert body["text"] == ""
    assert body["low_confidence"] is True


def test_upload_size_limit(voice_client):
    client, _, _ = voice_client(voice_max_upload_bytes=1000)
    response = client.post(
        "/voice/transcribe", files={"audio": ("a.webm", b"x" * 1001, "audio/webm")}
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "AUDIO_TOO_LARGE"


def test_audio_duration_limit(voice_client):
    client, _, _ = voice_client(
        whisper=FakeWhisper(duration=120.0), voice_max_audio_seconds=60
    )
    response = client.post(
        "/voice/transcribe", files={"audio": ("a.webm", b"x", "audio/webm")}
    )
    assert response.status_code == 413


def test_empty_and_undecodable_audio(voice_client):
    client, _, _ = voice_client()
    response = client.post(
        "/voice/transcribe", files={"audio": ("a.webm", b"", "audio/webm")}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "AUDIO_INVALID"

    client, _, _ = voice_client(whisper=FakeWhisper(error=ValueError("bad data")))
    response = client.post(
        "/voice/transcribe", files={"audio": ("a.webm", b"junk", "audio/webm")}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "AUDIO_INVALID"


def test_stt_disabled_returns_503_and_chat_still_works(voice_client, build_client, make_settings):
    settings = make_settings(voice_stt_enabled=False)
    client, _ = build_client(settings=settings)

    response = client.post(
        "/voice/transcribe", files={"audio": ("a.webm", b"x", "audio/webm")}
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "VOICE_UNAVAILABLE"

    session_id = client.post("/sessions", json={}).json()["session_id"]
    message = client.post(
        f"/sessions/{session_id}/messages",
        json={"content": "Une personne saigne beaucoup au bras."},
    )
    assert message.status_code == 200


def test_missing_whisper_dependency_degrades_gracefully(make_settings, monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "faster_whisper":
            raise ImportError("not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    service = SpeechToTextService(make_settings())
    assert service.is_available() is False
    from app.core.exceptions import VoiceUnavailableError

    with pytest.raises(VoiceUnavailableError):
        service.transcribe(b"audio")


def test_map_detected_language():
    assert map_detected_language("fr", None) is LanguageCode.FR
    assert map_detected_language("ar", LanguageCode.AR) is LanguageCode.AR
    assert map_detected_language("ar", LanguageCode.DARIJA) is LanguageCode.DARIJA
    assert map_detected_language("en", None) is LanguageCode.EN
    assert map_detected_language("en", LanguageCode.FR) is LanguageCode.EN


# --------------------------------------------------------------------- TTS


def test_synthesize_fixed_message(voice_client):
    client, _, engine = voice_client()
    text = messages.CLARIFICATION_MESSAGE[LanguageCode.FR]

    response = client.post("/voice/synthesize", json={"text": text, "language": "FR"})

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["cache-control"] == "no-store"
    assert float(response.headers["x-tts-latency-ms"]) >= 0
    assert response.headers["x-tts-audio-seconds"] == "1.0"
    assert response.content[:4] == b"RIFF"
    assert engine.calls == [(text, "fr")]


def test_synthesize_rendered_demo_answer(voice_client):
    """The exact assistant_message of a RETRIEVED_DEMO turn can be read aloud."""
    client, _, engine = voice_client()
    session_id = client.post("/sessions", json={}).json()["session_id"]
    turn = client.post(
        f"/sessions/{session_id}/messages",
        json={"content": "Une personne saigne beaucoup au bras."},
    ).json()
    assert turn["source_type"] == "RETRIEVED_DEMO"

    response = client.post(
        "/voice/synthesize",
        json={"text": turn["assistant_message"], "language": turn["language"]},
    )

    assert response.status_code == 200, response.text
    assert engine.calls[0][1] == "fr"


def test_synthesize_rejects_free_text(voice_client):
    client, _, engine = voice_client()
    response = client.post(
        "/voice/synthesize",
        json={"text": "Donnez 1 g de paracétamol toutes les 4 heures.", "language": "FR"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "SPEECH_TEXT_NOT_ALLOWED"
    assert engine.calls == []


def test_synthesize_rejects_tampered_document(voice_client):
    client, container, _ = voice_client()
    document = container.corpus.load_documents().documents[0]
    tampered = document.content + " Puis administrez un médicament."
    response = client.post("/voice/synthesize", json={"text": tampered})
    assert response.status_code == 403


def test_synthesize_when_engine_unavailable(build_client, make_settings):
    settings = make_settings(voice_tts_provider="disabled")
    client, _ = build_client(settings=settings)
    response = client.post(
        "/voice/synthesize",
        json={"text": messages.CLARIFICATION_MESSAGE[LanguageCode.FR]},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "VOICE_UNAVAILABLE"


def test_espeak_missing_binary_is_reported(build_client, make_settings):
    settings = make_settings(espeak_binary="definitely-not-installed-espeak")
    client, _ = build_client(settings=settings)
    status = client.get("/voice/status").json()
    assert status["tts"]["available"] is False
    response = client.post(
        "/voice/synthesize",
        json={"text": messages.CLARIFICATION_MESSAGE[LanguageCode.FR]},
    )
    assert response.status_code == 503


def test_allowlist_covers_all_fixed_messages_in_all_languages():
    allowed = build_allowlist([])
    for language in (LanguageCode.FR, LanguageCode.AR, LanguageCode.DARIJA, LanguageCode.EN):
        assert " ".join(messages.CLARIFICATION_MESSAGE[language].split()) in allowed
        assert " ".join(messages.UNAVAILABLE_MESSAGE[language].split()) in allowed


def test_voice_language_selection():
    assert voice_language("Bonjour", LanguageCode.FR) == "fr"
    assert voice_language("Hello", LanguageCode.EN) == "en"
    assert voice_language("مرحبا", LanguageCode.AR) == "ar"
    assert voice_language("Ma fhemtsh mzyan", LanguageCode.DARIJA) == "fr"
    assert voice_language("ما فهمتش مزيان", LanguageCode.DARIJA) == "ar"


def test_voice_status(voice_client):
    client, _, _ = voice_client()
    body = client.get("/voice/status").json()
    assert body["stt"]["provider"] == "faster-whisper"
    assert body["stt"]["available"] is True
    assert body["tts"]["available"] is True
    assert body["max_audio_seconds"] == 60


def test_synthesize_english_approved_card(voice_client):
    client, container, engine = voice_client()
    card = next(d for d in container.corpus.load_documents().documents if d.language is LanguageCode.EN)
    text = f"{messages.DEMO_CONTENT_HEADER[LanguageCode.EN]}\n\n{card.content}\n\n{messages.DEMO_CONTENT_FOOTER[LanguageCode.EN]}"
    assert client.post("/voice/synthesize", json={"text": text, "language": "EN"}).status_code == 403
    from app.core.guidance import excerpts
    text = excerpts(card)[0]
    response = client.post("/voice/synthesize", json={"text": text, "language": "EN"})
    assert response.status_code == 200
    assert engine.calls == [(text, "en")]
    assert response.content[:4] == b"RIFF"
