from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.config import get_settings

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    ready: bool  # True when the chat pipeline (indexes, models, sessions) is loaded


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health(request: Request) -> HealthResponse:
    """Liveness and readiness. Exposes no secrets or internal configuration."""
    settings = get_settings()
    return HealthResponse(status="ok", app=settings.app_name, version=settings.app_version, ready=getattr(request.app.state, "pipeline", None) is not None)
