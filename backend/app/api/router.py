from fastapi import APIRouter

from app.api import health

# Top-level router. Chat and session routes (/api/v1/...) are added in Phase 8.
api_router = APIRouter()
api_router.include_router(health.router)
