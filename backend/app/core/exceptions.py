"""Application exceptions and FastAPI exception handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class for safe, structured API errors."""

    status_code = 500
    code = "INTERNAL_ERROR"
    message = "An unexpected error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: Any | None = None,
        status_code: int | None = None,
    ) -> None:
        self.message = message or self.message
        self.details = details
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)


class SessionNotFoundError(AppError):
    status_code = 404
    code = "SESSION_NOT_FOUND"
    message = "The requested session does not exist."


class SessionExpiredError(AppError):
    status_code = 410
    code = "SESSION_EXPIRED"
    message = "The session has expired. Start a new session."


class SessionClosedError(AppError):
    status_code = 409
    code = "SESSION_CLOSED"
    message = "The session is closed."


class SessionLimitError(AppError):
    status_code = 429
    code = "SESSION_MESSAGE_LIMIT"
    message = "The session message limit has been reached. Start a new session."


class ValidationAppError(AppError):
    status_code = 422
    code = "VALIDATION_ERROR"
    message = "The request payload is invalid."


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "SERVICE_UNAVAILABLE"
    message = "A required service is currently unavailable."


class CorpusError(AppError):
    status_code = 500
    code = "CORPUS_ERROR"
    message = "The demonstration corpus could not be processed."


class UnapprovedDocumentError(CorpusError):
    status_code = 422
    code = "UNAPPROVED_DOCUMENT"
    message = "Only APPROVED_DEMO documents may be indexed."


class VoiceUnavailableError(AppError):
    status_code = 503
    code = "VOICE_UNAVAILABLE"
    message = "The local voice engine is unavailable. Use the text input instead."


class AudioTooLargeError(AppError):
    status_code = 413
    code = "AUDIO_TOO_LARGE"
    message = "The audio recording is too large or too long."


class AudioInvalidError(AppError):
    status_code = 422
    code = "AUDIO_INVALID"
    message = "The audio recording could not be decoded."


class SpeechNotAllowedError(AppError):
    status_code = 403
    code = "SPEECH_TEXT_NOT_ALLOWED"
    message = (
        "Only fixed assistant messages and approved demonstration documents "
        "can be synthesized."
    )


def _error_payload(code: str, message: str, details: Any | None = None) -> dict:
    payload: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details is not None:
        payload["error"]["details"] = details
    return payload


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("application error: %s", exc.code)
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = []
        for error in exc.errors():
            location = ".".join(str(part) for part in error.get("loc", []))
            details.append(
                {
                    "field": location,
                    "type": error.get("type", "validation_error"),
                    "message": error.get("msg", "Invalid value"),
                }
            )
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                "VALIDATION_ERROR",
                "The request payload is invalid.",
                details,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error_handler(
        _: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        message = str(exc.detail) if exc.detail else "HTTP error"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload("HTTP_ERROR", message),
        )

    @app.exception_handler(Exception)
    async def _unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled exception: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=_error_payload(
                "INTERNAL_ERROR",
                "An unexpected internal error occurred.",
            ),
        )
