from fastapi import APIRouter
from pydantic import BaseModel

from app.config import get_settings

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    """Liveness check. Exposes no secrets or internal configuration."""
    settings = get_settings()
    return HealthResponse(status="ok", app=settings.app_name, version=settings.app_version)
