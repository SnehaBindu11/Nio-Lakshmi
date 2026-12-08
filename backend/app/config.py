"""Application settings, loaded from environment variables (and backend/.env locally).

Settings for later phases (Gemini, retrieval, sessions, CORS) are added in the phase that uses them.
Secrets must never be returned by any API endpoint or written to logs.
"""
from functools import lru_cache
from pathlib import Path

from pydantic import Field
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

    # Phase 3. The revision pins the exact MiniLM files (commit hash on Hugging Face) for reproducibility.
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_model_revision: str = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    chroma_persist_directory: str = "./chroma_db"
    # ChromaDB rule: 3-512 characters from [a-zA-Z0-9._-], starting and ending with a letter or digit.
    # The "__building"/"__previous" suffixes used during re-indexing must also stay valid, so keep it under 480.
    chroma_collection_name: str = Field(default="faq", pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,478}[a-zA-Z0-9]$")
    retrieval_top_k: int = Field(default=10, ge=1, le=100)
    # Phase 4
    rrf_k: int = Field(default=60, ge=1)
    bm25_index_path: str = "./bm25_index.json"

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

    @property
    def bm25_index_file(self) -> Path:
        return self._resolve(self.bm25_index_path)

    @property
    def chroma_directory(self) -> Path:
        return self._resolve(self.chroma_persist_directory)


@lru_cache
def get_settings() -> Settings:
    return Settings()
