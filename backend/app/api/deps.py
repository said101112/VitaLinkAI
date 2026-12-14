"""FastAPI dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.services.container import ServiceContainer


def get_container(request: Request) -> ServiceContainer:
    container = getattr(request.app.state, "container", None)
    if container is None:  # pragma: no cover - lifespan always sets it
        raise RuntimeError("Service container is not initialized")
    return container


ContainerDep = Annotated[ServiceContainer, Depends(get_container)]
