from fastapi import FastAPI

from app.api.errors import register_error_handlers
from app.api.router import api_router
from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=settings.app_version)
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
