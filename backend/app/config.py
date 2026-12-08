"""Application settings, loaded from environment variables (and backend/.env locally).

Phase 1 defines only what the foundation needs. Settings for later phases
(Gemini, retrieval, sessions, CORS) are added in the phase that uses them.
Secrets must never be returned by any API endpoint or written to logs.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # extra="ignore": backend/.env also holds values (e.g. GEMINI_API_KEY) that
    # are not yet modelled here; they must not cause a startup error.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Nio Lakshmi API"
    app_version: str = "0.1.0"
    environment: str = "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
