"""Local speech-to-text with Whisper (faster-whisper / CTranslate2).

Design constraints (S2-03):
- 100 % local inference: the model is downloaded once into the local cache,
  audio never leaves the machine.
- Audio is decoded from memory and discarded after transcription. Neither the
  audio nor the transcript is written to disk or to the logs.
- The model is loaded lazily on the first request so the API starts quickly
  and stays available (text-only) when the optional dependency is missing.
- The transcript is only a *proposal*: the interface asks the user to confirm
  or correct it before it enters the message flow.
"""

from __future__ import annotations

import asyncio
import io
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from app.config import Settings
from app.core.exceptions import (
    AudioInvalidError,
    AudioTooLargeError,
    VoiceUnavailableError,
)
from app.models.enums import LanguageCode

logger = logging.getLogger(__name__)

# Whisper has no "darija" code: Moroccan Arabic is transcribed with the Arabic
# model ("ar"), mostly in Arabic script. Code-switching with French is common.
WHISPER_LANGUAGE_HINTS: dict[LanguageCode, str | None] = {
    LanguageCode.FR: "fr",
    LanguageCode.EN: "en",
    LanguageCode.AR: "ar",
    LanguageCode.DARIJA: "ar",
    LanguageCode.UNKNOWN: None,
}

# Short decoder prompts nudge Whisper towards the expected register without
# adding any content to the transcript.
INITIAL_PROMPTS: dict[LanguageCode, str | None] = {
    LanguageCode.FR: "Description d'une situation d'urgence.",
    LanguageCode.EN: "A description of an emergency situation.",
    LanguageCode.AR: "وصف حالة طارئة.",
    LanguageCode.DARIJA: "واحد الحالة ديال الطوارئ.",
    LanguageCode.UNKNOWN: None,
}


@dataclass
class TranscriptionResult:
    text: str
    detected_language: str | None
    language_probability: float | None
    suggested_language: LanguageCode
    audio_duration_seconds: float
    avg_logprob: float | None
    low_confidence: bool
    model: str
    model_load_ms: float
    transcription_ms: float
    real_time_factor: float | None
    segments: list[dict[str, Any]] = field(default_factory=list)


def map_detected_language(
    detected: str | None, requested: LanguageCode | None
) -> LanguageCode:
    """Map Whisper's ISO code to the chatbot language codes.

    Whisper cannot tell Darija from Arabic acoustically, so an explicit DARIJA
    preference is preserved when Arabic is detected.
    """
    if detected == "fr":
        return LanguageCode.FR
    if detected == "en":
        return LanguageCode.EN
    if detected == "ar":
        if requested is LanguageCode.DARIJA:
            return LanguageCode.DARIJA
        return LanguageCode.AR
    return requested or LanguageCode.UNKNOWN


class SpeechToTextService:
    def __init__(self, settings: Settings, *, model: Any | None = None) -> None:
        self._settings = settings
        self._model = model
        self._model_load_ms = 0.0
        self._lock = threading.Lock()
        self._load_error: str | None = None

    @property
    def enabled(self) -> bool:
        return self._settings.voice_stt_enabled

    @property
    def loaded(self) -> bool:
        return self._model is not None

    @property
    def model_name(self) -> str:
        return self._settings.whisper_model

    def is_available(self) -> bool:
        """Cheap check: enabled and dependency importable (no model load)."""
        if not self.enabled:
            return False
        if self._model is not None:
            return True
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            return False
        return True

    def _ensure_model(self) -> tuple[Any, float]:
        """Load the model once; returns (model, load time of *this* call)."""
        if self._model is not None:
            return self._model, 0.0
        with self._lock:
            if self._model is not None:
                return self._model, 0.0
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                self._load_error = "faster-whisper is not installed"
                raise VoiceUnavailableError(
                    "Speech recognition is not installed on this server. "
                    "Use the text input instead."
                ) from exc
            started = time.perf_counter()
            try:
                self._model = WhisperModel(
                    self._settings.whisper_model,
                    device=self._settings.whisper_device,
                    compute_type=self._settings.whisper_compute_type,
                    cpu_threads=self._settings.whisper_cpu_threads,
                    download_root=self._settings.whisper_download_root,
                )
            except Exception as exc:
                self._load_error = type(exc).__name__
                logger.warning("whisper model load failed: %s", type(exc).__name__)
                raise VoiceUnavailableError(
                    "The local speech recognition model could not be loaded. "
                    "Use the text input instead."
                ) from exc
            self._model_load_ms = round((time.perf_counter() - started) * 1000, 1)
            logger.info(
                "whisper model loaded model=%s device=%s compute_type=%s load_ms=%s",
                self._settings.whisper_model,
                self._settings.whisper_device,
                self._settings.whisper_compute_type,
                self._model_load_ms,
            )
            return self._model, self._model_load_ms

    def warm_up(self) -> float:
        """Load the model ahead of the first request; returns the load time."""
        _, load_ms = self._ensure_model()
        return load_ms or self._model_load_ms

    def transcribe(
        self, audio: bytes, language: LanguageCode | None = None
    ) -> TranscriptionResult:
        if not self.enabled:
            raise VoiceUnavailableError("Speech recognition is disabled.")
        if not audio:
            raise AudioInvalidError("The audio recording is empty.")
        if len(audio) > self._settings.voice_max_upload_bytes:
            raise AudioTooLargeError(
                f"The audio recording exceeds {self._settings.voice_max_upload_bytes} bytes."
            )

        model, load_ms = self._ensure_model()
        requested = language or LanguageCode.UNKNOWN
        started = time.perf_counter()
        try:
            segments_iter, info = model.transcribe(
                io.BytesIO(audio),
                language=WHISPER_LANGUAGE_HINTS.get(requested),
                initial_prompt=INITIAL_PROMPTS.get(requested),
                beam_size=self._settings.whisper_beam_size,
                vad_filter=True,
                condition_on_previous_text=False,
            )
        except Exception as exc:
            # PyAV raises InvalidDataError & co. for garbage input.
            raise AudioInvalidError() from exc

        duration = float(getattr(info, "duration", 0.0) or 0.0)
        if duration > self._settings.voice_max_audio_seconds:
            raise AudioTooLargeError(
                f"The audio recording exceeds {self._settings.voice_max_audio_seconds:.0f} seconds."
            )

        segments: list[dict[str, Any]] = []
        logprobs: list[float] = []
        try:
            for segment in segments_iter:
                segments.append(
                    {
                        "start": round(float(segment.start), 2),
                        "end": round(float(segment.end), 2),
                        "text": segment.text.strip(),
                        "avg_logprob": round(float(segment.avg_logprob), 3),
                        "no_speech_prob": round(float(segment.no_speech_prob), 3),
                    }
                )
                logprobs.append(float(segment.avg_logprob))
        except Exception as exc:
            raise AudioInvalidError() from exc
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

        text = " ".join(s["text"] for s in segments if s["text"]).strip()
        avg_logprob = round(sum(logprobs) / len(logprobs), 3) if logprobs else None
        low_confidence = (
            not text
            or avg_logprob is None
            or avg_logprob < self._settings.voice_low_confidence_logprob
        )
        detected = getattr(info, "language", None)
        probability = getattr(info, "language_probability", None)
        rtf = round((elapsed_ms / 1000) / duration, 3) if duration > 0 else None

        # Only metrics are logged, never the transcript content.
        logger.info(
            "transcription done model=%s lang=%s duration_s=%.2f latency_ms=%s rtf=%s",
            self._settings.whisper_model,
            detected,
            duration,
            elapsed_ms,
            rtf,
        )
        return TranscriptionResult(
            text=text,
            detected_language=detected,
            language_probability=(
                round(float(probability), 3) if probability is not None else None
            ),
            suggested_language=map_detected_language(detected, language),
            audio_duration_seconds=round(duration, 2),
            avg_logprob=avg_logprob,
            low_confidence=low_confidence,
            model=self._settings.whisper_model,
            model_load_ms=load_ms,
            transcription_ms=elapsed_ms,
            real_time_factor=rtf,
            segments=segments,
        )

    async def transcribe_async(
        self, audio: bytes, language: LanguageCode | None = None
    ) -> TranscriptionResult:
        return await asyncio.to_thread(self.transcribe, audio, language)
