"""Local text-to-speech restricted to fixed, pre-approved texts.

Safety model (S2-03): the voice channel must not become a way to make the
assistant *say* something that it would not *display*. The synthesis endpoint
therefore only accepts:

- the fixed deterministic messages of ``app.core.messages`` (clarification,
  fallbacks, disclaimers), and
- the exact content of ``APPROVED_DEMO`` corpus documents, alone or wrapped in
  the standard header/footer exactly as the workflow renders it.

Any other text is refused with ``SPEECH_TEXT_NOT_ALLOWED``.

Engines (all local, no network):
- ``espeak``: espeak-ng binary, light (~10 MB), robotic but supports FR + AR + EN.
- ``piper``: piper-tts neural voices (.onnx), better quality, ~60 MB/voice.
- ``disabled``: the interface stays text-only.
"""

from __future__ import annotations

import asyncio
import io
import logging
import re
import shutil
import subprocess
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from app.config import Settings
from app.core import messages
from app.core.exceptions import (
    SpeechNotAllowedError,
    ValidationAppError,
    VoiceUnavailableError,
)
from app.models.enums import LanguageCode

logger = logging.getLogger(__name__)

_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_WHITESPACE = re.compile(r"\s+")

FIXED_MESSAGE_TABLES: tuple[dict[LanguageCode, str], ...] = tuple(
    value
    for name, value in vars(messages).items()
    if name.isupper() and isinstance(value, dict)
)


def normalize_text(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def voice_language(text: str, language: LanguageCode | None) -> str:
    """Pick the engine language: "ar", "fr", or "en".

    Darija in this corpus is written in Latin script (arabizi), which an
    Arabic voice cannot read; the French voice is the least-bad local option.
    Darija written in Arabic script is read by the Arabic voice.
    """
    if language is LanguageCode.AR:
        return "ar"
    if language is LanguageCode.FR:
        return "fr"
    if language is LanguageCode.EN:
        return "en"
    return "ar" if _ARABIC_SCRIPT.search(text) else "fr"


def build_allowlist(document_contents: Iterable[str]) -> set[str]:
    allowed: set[str] = set()
    for table in FIXED_MESSAGE_TABLES:
        allowed.update(normalize_text(text) for text in table.values())
    headers = set(messages.DEMO_CONTENT_HEADER.values())
    footers = set(messages.DEMO_CONTENT_FOOTER.values())
    for content in document_contents:
        allowed.add(normalize_text(content))
        for header in headers:
            for footer in footers:
                allowed.add(normalize_text(f"{header}\n\n{content}\n\n{footer}"))
    return allowed


@dataclass
class SynthesisResult:
    audio: bytes
    media_type: str
    provider: str
    voice: str
    synthesis_ms: float
    audio_duration_seconds: float | None
    characters: int


def _wav_duration(audio: bytes) -> float | None:
    try:
        with wave.open(io.BytesIO(audio), "rb") as wav:
            frames = wav.getnframes()
            rate = wav.getframerate()
            return round(frames / rate, 2) if rate else None
    except Exception:
        return None


def _import_piper_voice() -> Any | None:
    """piper-tts >= 1.3 ships ``piper_tts``; older releases ship ``piper``."""
    try:
        from piper_tts import PiperVoice  # type: ignore[import-not-found]
    except ImportError:
        try:
            from piper import PiperVoice  # type: ignore[import-not-found,no-redef]
        except ImportError:
            return None
    return PiperVoice


class TextToSpeechService:
    def __init__(
        self,
        settings: Settings,
        *,
        document_loader: Callable[[], Iterable[str]] | None = None,
        engine: Callable[[str, str], tuple[bytes, str]] | None = None,
    ) -> None:
        self._settings = settings
        self._document_loader = document_loader or (lambda: [])
        self._engine_override = engine
        self._allowlist: set[str] | None = None
        self._allowlist_lock = threading.Lock()
        self._piper_voices: dict[str, Any] = {}
        self._piper_lock = threading.Lock()

    @property
    def provider(self) -> str:
        return self._settings.voice_tts_provider

    # ------------------------------------------------------------------ policy
    def _get_allowlist(self) -> set[str]:
        if self._allowlist is not None:
            return self._allowlist
        with self._allowlist_lock:
            if self._allowlist is None:
                try:
                    contents = list(self._document_loader())
                except Exception as exc:
                    logger.warning(
                        "tts allowlist: corpus unavailable (%s); fixed messages only",
                        type(exc).__name__,
                    )
                    contents = []
                self._allowlist = build_allowlist(contents)
        return self._allowlist

    def is_allowed(self, text: str) -> bool:
        return normalize_text(text) in self._get_allowlist()

    # ------------------------------------------------------------ availability
    def is_available(self) -> bool:
        if self._engine_override is not None:
            return True
        if self.provider == "espeak":
            return shutil.which(self._settings.espeak_binary) is not None
        if self.provider == "piper":
            if _import_piper_voice() is None:
                return False
            return any(self._piper_voice_path(lang).exists() for lang in ("fr", "ar", "en"))
        return False

    def supported_languages(self) -> list[str]:
        if not self.is_available():
            return []
        if self.provider == "piper" and self._engine_override is None:
            return [
                lang for lang in ("fr", "ar", "en") if self._piper_voice_path(lang).exists()
            ]
        return ["fr", "ar", "en"]

    # ----------------------------------------------------------------- engines
    def _espeak(self, text: str, lang: str) -> tuple[bytes, str]:
        binary = shutil.which(self._settings.espeak_binary)
        if binary is None:
            raise VoiceUnavailableError("espeak-ng is not installed on this server.")
        # Text goes through stdin (never through the shell or argv).
        completed = subprocess.run(
            [
                binary,
                "-v",
                lang,
                "-s",
                str(self._settings.espeak_speed_wpm),
                "-b",
                "1",
                "--stdin",
                "--stdout",
            ],
            input=text.encode("utf-8"),
            capture_output=True,
            timeout=self._settings.tts_timeout_seconds,
            check=False,
        )
        if completed.returncode != 0 or not completed.stdout:
            raise VoiceUnavailableError("The local speech synthesizer failed.")
        return completed.stdout, f"espeak-ng:{lang}"

    def _piper_voice_path(self, lang: str) -> Path:
        name = {"ar": self._settings.piper_voice_ar, "fr": self._settings.piper_voice_fr,
                "en": self._settings.piper_voice_en}[lang]
        return Path(self._settings.piper_voices_dir).expanduser() / f"{name}.onnx"

    def _piper(self, text: str, lang: str) -> tuple[bytes, str]:
        path = self._piper_voice_path(lang)
        if not path.exists():
            raise VoiceUnavailableError(f"No local Piper voice installed for '{lang}'.")
        PiperVoice = _import_piper_voice()
        if PiperVoice is None:
            raise VoiceUnavailableError("piper-tts is not installed.")
        with self._piper_lock:
            voice = self._piper_voices.get(lang)
            if voice is None:
                voice = PiperVoice.load(str(path))
                self._piper_voices[lang] = voice
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as wav_file:
                if hasattr(voice, "synthesize_wav"):  # piper-tts >= 1.3
                    voice.synthesize_wav(text, wav_file)
                else:  # piper-tts 1.2
                    voice.synthesize(text, wav_file)
        return buffer.getvalue(), f"piper:{path.stem}"

    def _run_engine(self, text: str, lang: str) -> tuple[bytes, str]:
        if self._engine_override is not None:
            return self._engine_override(text, lang)
        if self.provider == "espeak":
            return self._espeak(text, lang)
        if self.provider == "piper":
            return self._piper(text, lang)
        raise VoiceUnavailableError("Speech synthesis is disabled.")

    # --------------------------------------------------------------- public API
    def synthesize(
        self, text: str, language: LanguageCode | None = None
    ) -> SynthesisResult:
        if self.provider == "disabled" and self._engine_override is None:
            raise VoiceUnavailableError("Speech synthesis is disabled.")
        cleaned = text.strip()
        if not cleaned:
            raise ValidationAppError("Nothing to synthesize.")
        if len(cleaned) > self._settings.tts_max_chars:
            raise ValidationAppError(
                f"Text exceeds the synthesis limit of {self._settings.tts_max_chars} characters."
            )
        if not self.is_allowed(cleaned):
            raise SpeechNotAllowedError()

        lang = voice_language(cleaned, language)
        started = time.perf_counter()
        try:
            audio, voice = self._run_engine(cleaned, lang)
        except VoiceUnavailableError:
            raise
        except subprocess.TimeoutExpired as exc:
            raise VoiceUnavailableError("The local speech synthesizer timed out.") from exc
        except Exception as exc:
            logger.warning("tts engine failed: %s", type(exc).__name__)
            raise VoiceUnavailableError("The local speech synthesizer failed.") from exc
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        duration = _wav_duration(audio)
        logger.info(
            "synthesis done provider=%s voice=%s chars=%s latency_ms=%s audio_s=%s",
            self.provider,
            voice,
            len(cleaned),
            elapsed_ms,
            duration,
        )
        return SynthesisResult(
            audio=audio,
            media_type="audio/wav",
            provider=self.provider,
            voice=voice,
            synthesis_ms=elapsed_ms,
            audio_duration_seconds=duration,
            characters=len(cleaned),
        )

    async def synthesize_async(
        self, text: str, language: LanguageCode | None = None
    ) -> SynthesisResult:
        return await asyncio.to_thread(self.synthesize, text, language)
