"""Application settings, loaded from environment variables (and backend/.env locally).

Settings for later phases (Gemini, retrieval, sessions, CORS) are added in the phase that uses them.
Secrets must never be returned by any API endpoint or written to logs.
"""
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]

LOCALHOST_ORIGIN = re.compile(r"^http://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?$")
# Production origins: https only, a real DNS name (lowercase, at least two labels, last label not numeric so no IPv4 literals),
# optional port, nothing else (no path, query, credentials or wildcard).
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
HTTPS_ORIGIN = re.compile(rf"^https://(?:{_LABEL}\.)+(?!\d+(?::|$)){_LABEL}(?::\d{{1,5}})?$")

# Per the official deprecations page (2026-12-08) these ids are not served as named: the provider re-routes
# them to another model automatically. Using one would be a silent model switch.
SILENTLY_ROUTED_MODELS = frozenset({"gemini-2.5-flash", "gemini-2.5-pro", "gemini-3.5-flash", "gemini-3.7-flash", "gemini-4-argon"})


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

    # Phase 5 (Gemini). The key is a SecretStr so it never appears in repr(), logs or error messages.
    gemini_api_key: SecretStr | None = None
    # Model ids are intentionally configuration, never hardcoded. Approved 2026-12-08 (docs/GEMINI_VERIFICATION.md):
    # gemini-3.5-flash-lite (query understanding) and gemini-3.8-flash (answers).
    gemini_normalizer_model: str = ""
    gemini_answer_model: str = ""
    gemini_timeout_seconds: float = Field(default=20.0, gt=0, le=120)   # per HTTP phase of one attempt; equal to the deadline so the deadline is the one real limit
    gemini_deadline_seconds: float = Field(default=20.0, gt=0, le=300)  # hard limit for one whole call incl. retries
    # Total attempts per call, same model only. 1 = no retry. The SDK's own default is 5 requests over ~7 s
    # (verified), so the policy is set explicitly.
    gemini_max_attempts: int = Field(default=2, ge=1, le=4)
    gemini_normalizer_thinking_level: Literal["minimal", "low", "medium", "high"] = "minimal"
    # gemini-3.8-flash supports low/medium/high (default medium) and does NOT support "minimal". Thinking tokens are billed as output.
    gemini_answer_thinking_level: Literal["low", "medium", "high"] = "low"
    # Fail-closed privacy switch: real FAQ content is sent to Gemini (answer step) ONLY when the owner has confirmed
    # that the API key is on a paid tier (free-tier content may be used by Google to improve its products).
    gemini_paid_tier_confirmed: bool = False
    answer_max_evidence: int = Field(default=5, ge=1, le=10)
    fallback_messages_path: str = ""    # optional JSON overriding the default fallback/conflict texts

    # Phase 8 (API). The relevance gate threshold is PRELIMINARY: calibrated 2026-12-09 on 52 in-scope and 32 out-of-scope
    # English queries (scripts/calibrate_relevance.py); in-scope top-1 distance max 0.625, out-of-scope min 0.663.
    # Re-calibrate on the native-reviewed evaluation set before relying on it.
    relevance_max_distance: float = Field(default=0.65, gt=0, le=2)
    rate_limit_requests: int = Field(default=20, ge=1, le=10000)        # per client address and window, chat + reset
    rate_limit_window_seconds: float = Field(default=60.0, gt=0, le=3600)
    max_request_bytes: int = Field(default=16384, ge=256, le=1_048_576)
    # CORS: explicit origins only. Comma-separated; no wildcards. https://<dns-name>[:port] for real websites; http only for localhost
    # (owner decision 2026-12-09, relaxed from localhost-only after the owner approved exact https origins).
    frontend_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # Spec section 11 values (MAX_MESSAGE_LENGTH is a provisional default awaiting owner confirmation).
    max_message_length: int = Field(default=1000, ge=1, le=10000)
    max_conversation_turns: int = Field(default=10, ge=1, le=50)
    # Phase 7: in-memory sessions (process-local; lost on restart; single worker only).
    session_expiry_minutes: int = Field(default=30, ge=1, le=1440)          # idle time after which a session is deleted
    session_max_count: int = Field(default=5000, ge=1, le=1_000_000)        # memory bound; least recently active is evicted
    session_cleanup_interval_seconds: float = Field(default=60.0, gt=0, le=3600)

    @field_validator("frontend_allowed_origins")
    @classmethod
    def _origins_are_exact_and_safe(cls, value: str) -> str:
        for origin in (o.strip() for o in value.split(",") if o.strip()):
            if not (LOCALHOST_ORIGIN.fullmatch(origin) or HTTPS_ORIGIN.fullmatch(origin)):
                raise ValueError(
                    f"Origin '{origin}' is not allowed. Use an exact https://<domain>[:port] origin (no wildcard, path, credentials or IP "
                    "address), or http://localhost[:port] for local development."
                )
        return value

    @property
    def allowed_origins(self) -> list[str]:
        return list(dict.fromkeys(o.strip() for o in self.frontend_allowed_origins.split(",") if o.strip()))

    @property
    def docs_enabled(self) -> bool:
        return self.environment.lower() == "development"

    @field_validator("gemini_normalizer_model", "gemini_answer_model")
    @classmethod
    def _model_id_is_safe(cls, value: str) -> str:
        """Accept empty (not configured) or a plausible id that is not known to be silently re-routed."""
        value = value.strip()
        if not value:
            return value
        if not re.fullmatch(r"gemini-[a-z0-9][a-z0-9.\-]*", value):
            raise ValueError(f"'{value}' is not a valid Gemini model identifier.")
        if value in SILENTLY_ROUTED_MODELS:
            raise ValueError(
                f"'{value}' is deprecated or withdrawn and the provider silently routes it to a different model. "
                "Choose an explicit supported model (see docs/GEMINI_VERIFICATION.md)."
            )
        return value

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
    def fallback_messages_file(self) -> Path | None:
        return self._resolve(self.fallback_messages_path) if self.fallback_messages_path.strip() else None

    @property
    def bm25_index_file(self) -> Path:
        return self._resolve(self.bm25_index_path)

    @property
    def chroma_directory(self) -> Path:
        return self._resolve(self.chroma_persist_directory)


@lru_cache
def get_settings() -> Settings:
    return Settings()
