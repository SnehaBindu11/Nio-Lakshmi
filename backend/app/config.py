"""Application settings, loaded from environment variables (and backend/.env locally).

Settings for later phases (Gemini, retrieval, sessions, CORS) are added in the phase that uses them.
Secrets must never be returned by any API endpoint or written to logs.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    # The .env path is anchored to backend/ so it works from any working directory.
    # extra="ignore": .env also holds values (e.g. GEMINI_API_KEY) not yet modelled here.
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Nio Lakshmi API"
    app_version: str = "0.1.0"
    environment: str = "development"

    # Phase 2. Relative paths are resolved against backend/, not the current directory.
    faq_file_path: str = "../data/FAQ.xlsx"
    faq_snapshot_path: str = "../data/faq_snapshot.json"

    @staticmethod
    def _resolve(value: str) -> Path:
        path = Path(value).expanduser()
        return path if path.is_absolute() else (BACKEND_DIR / path).resolve()

    @property
    def faq_file(self) -> Path:
        return self._resolve(self.faq_file_path)

    @property
    def faq_snapshot(self) -> Path:
        return self._resolve(self.faq_snapshot_path)


@lru_cache
def get_settings() -> Settings:
    return Settings()
