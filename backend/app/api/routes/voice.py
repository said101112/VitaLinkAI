"""Voice channel endpoints (S2-03): local STT and fixed-text TTS.

The voice channel never bypasses the text pipeline:
1. ``POST /voice/transcribe`` returns a transcript *proposal*;
2. the user confirms or corrects it in the interface;
3. the confirmed text goes through ``POST /sessions/{id}/messages`` exactly
   like a typed message (same NLP, same safety rules);
4. ``POST /voice/synthesize`` reads aloud only fixed messages or approved
   demonstration documents.
"""

from __future__ import annotations

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.api.deps import ContainerDep
from app.core.exceptions import AudioTooLargeError
from app.models.enums import LanguageCode

router = APIRouter(prefix="/voice", tags=["voice"])


class VoiceEngineStatus(BaseModel):
    enabled: bool
    available: bool
    provider: str
    model: str | None = None
    loaded: bool | None = None
    languages: list[str] = Field(default_factory=list)


class VoiceStatusResponse(BaseModel):
    stt: VoiceEngineStatus
    tts: VoiceEngineStatus
    max_audio_seconds: float
    max_upload_bytes: int


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float


class TranscriptionResponse(BaseModel):
    text: str
    detected_language: str | None
    language_probability: float | None
    suggested_language: LanguageCode
    audio_duration_seconds: float
    avg_logprob: float | None
    low_confidence: bool
    requires_confirmation: bool = True
    model: str
    model_load_ms: float
    transcription_ms: float
    real_time_factor: float | None
    segments: list[TranscriptSegment]


class SynthesisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    language: LanguageCode | None = None


@router.get("/status", response_model=VoiceStatusResponse)
async def voice_status(container: ContainerDep) -> VoiceStatusResponse:
    settings = container.settings
    stt_available = container.stt.is_available()
    tts_available = settings.voice_tts_provider != "disabled" and container.tts.is_available()
    return VoiceStatusResponse(
        stt=VoiceEngineStatus(
            enabled=settings.voice_stt_enabled,
            available=stt_available,
            provider="faster-whisper",
            model=settings.whisper_model,
            loaded=container.stt.loaded,
            languages=["fr", "ar", "en"] if stt_available else [],
        ),
        tts=VoiceEngineStatus(
            enabled=settings.voice_tts_provider != "disabled",
            available=tts_available,
            provider=settings.voice_tts_provider,
            languages=container.tts.supported_languages() if tts_available else [],
        ),
        max_audio_seconds=settings.voice_max_audio_seconds,
        max_upload_bytes=settings.voice_max_upload_bytes,
    )


@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe(
    container: ContainerDep,
    audio: UploadFile = File(..., description="Recorded audio (webm/ogg/wav/mp3)"),
    language: LanguageCode | None = Form(default=None),
) -> TranscriptionResponse:
    limit = container.settings.voice_max_upload_bytes
    # Read at most limit + 1 bytes: never buffer an unbounded upload.
    payload = await audio.read(limit + 1)
    await audio.close()
    if len(payload) > limit:
        raise AudioTooLargeError(f"The audio recording exceeds {limit} bytes.")
    result = await container.stt.transcribe_async(payload, language)
    del payload  # audio is never kept beyond this request
    return TranscriptionResponse(
        text=result.text,
        detected_language=result.detected_language,
        language_probability=result.language_probability,
        suggested_language=result.suggested_language,
        audio_duration_seconds=result.audio_duration_seconds,
        avg_logprob=result.avg_logprob,
        low_confidence=result.low_confidence,
        model=result.model,
        model_load_ms=result.model_load_ms,
        transcription_ms=result.transcription_ms,
        real_time_factor=result.real_time_factor,
        segments=[TranscriptSegment(**segment) for segment in result.segments],
    )


@router.post(
    "/synthesize",
    response_class=Response,
    responses={200: {"content": {"audio/wav": {}}}},
)
async def synthesize(payload: SynthesisRequest, container: ContainerDep) -> Response:
    result = await container.tts.synthesize_async(payload.text, payload.language)
    headers = {
        "Cache-Control": "no-store",
        "X-TTS-Provider": result.provider,
        "X-TTS-Voice": result.voice,
        "X-TTS-Latency-Ms": str(result.synthesis_ms),
    }
    if result.audio_duration_seconds is not None:
        headers["X-TTS-Audio-Seconds"] = str(result.audio_duration_seconds)
    return Response(content=result.audio, media_type=result.media_type, headers=headers)
