"""FastAPI application factory."""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import health, messages, retrieval, sessions, voice
from app.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.services.container import ServiceContainer

logger = logging.getLogger("app")
request_logger = logging.getLogger("app.request")

DESCRIPTION = """
Local, safety-first prototype of an agentic first-aid assistance chatbot.

**Safety model**
- The local LLM only extracts a strict JSON classification. It never generates
  medical instructions, diagnoses, or treatments.
- All workflow transitions and corpus filters are deterministic Python rules.
- Only documents marked `APPROVED_DEMO` in the demonstration corpus can be
  returned, and only for the exact scenario and language selected by the
  deterministic layer.
- This prototype is not medically validated and does not contact emergency
  services.
"""


def create_app(
    settings: Settings | None = None, container: ServiceContainer | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active_container = (
            container
            if container is not None
            else ServiceContainer(settings=settings)
        )
        app.state.container = active_container
        await active_container.initialize()
        logger.info(
            "application started environment=%s ollama_model=%s embedding_provider=%s",
            settings.environment,
            settings.ollama_model,
            settings.embedding_provider,
        )
        try:
            yield
        finally:
            await active_container.close()
            logger.info("application shutdown complete")

    app = FastAPI(
        title=settings.app_name,
        description=DESCRIPTION,
        version=settings.app_version,
        root_path=settings.api_root_path,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=[
            "X-Request-ID",
            "X-TTS-Provider",
            "X-TTS-Voice",
            "X-TTS-Latency-Ms",
            "X-TTS-Audio-Seconds",
        ],
    )

    register_exception_handlers(app)

    @app.middleware("http")
    async def _request_logging(request: Request, call_next):
        request_id = str(uuid.uuid4())
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            request_logger.exception(
                "http_request_failed",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": getattr(request.scope.get("route"), "path", "/"),
                    "status_code": 500,
                    "duration_ms": duration_ms,
                },
            )
            raise
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        request_logger.info(
            "http_request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": getattr(request.scope.get("route"), "path", "/"),
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    if settings.secure_web_auth:
        from app.api.routes.web_auth import create_auth_router

        app.include_router(create_auth_router(settings.secure_auth_key_file))

    app.include_router(health.router)
    app.include_router(sessions.router)
    app.include_router(messages.router)
    app.include_router(retrieval.router)
    app.include_router(voice.router)

    @app.get("/", include_in_schema=False)
    async def root() -> dict:
        prefix = settings.api_root_path.rstrip("/")
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "docs": f"{prefix}/docs" if prefix else "/docs",
            "environment": settings.environment,
            "safety": (
                "Academic prototype, not medically validated. The LLM never "
                "generates medical instructions; only approved synthetic demo "
                "documents can be returned."
            ),
        }

    return app


app = create_app()
