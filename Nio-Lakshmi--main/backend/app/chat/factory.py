"""Builds the production ChatPipeline from settings (loads the embedding model and the persisted indexes)."""
import logging

from app.answering import AnswerService, FallbackMessages
from app.chat.pipeline import ChatPipeline
from app.chat.relevance import RelevanceGate
from app.config import Settings
from app.ingestion.snapshot import SnapshotError, load_snapshot
from app.llm import GeminiInteractionsClient, LLMConfigurationError
from app.retrieval import EmbeddingModel, load_hybrid_retriever, records_fingerprint
from app.sessions import build_session_manager
from app.understanding import QueryUnderstandingService

log = logging.getLogger("nio.startup")


def build_pipeline(settings: Settings) -> ChatPipeline:
    """Raises LLMConfigurationError, RetrievalError or FallbackConfigError if something needed is missing or invalid."""
    if settings.gemini_api_key is None:
        raise LLMConfigurationError("GEMINI_API_KEY is not configured.")
    client = GeminiInteractionsClient(
        settings.gemini_api_key.get_secret_value(),
        timeout_seconds=settings.gemini_timeout_seconds, max_attempts=settings.gemini_max_attempts, deadline_seconds=settings.gemini_deadline_seconds,
    )
    embedder = EmbeddingModel(settings.embedding_model_name, settings.embedding_model_revision)
    retriever = load_hybrid_retriever(settings, embedder)
    _warn_if_index_is_older_than_snapshot(settings, retriever)
    understanding = QueryUnderstandingService(
        client, model=settings.gemini_normalizer_model, thinking_level=settings.gemini_normalizer_thinking_level,
        max_turns=settings.max_conversation_turns, max_message_length=settings.max_message_length,
    )
    fallbacks = FallbackMessages.load(settings.fallback_messages_file)
    answers = AnswerService(
        client, model=settings.gemini_answer_model, thinking_level=settings.gemini_answer_thinking_level, fallbacks=fallbacks,
        faq_content_allowed=settings.gemini_paid_tier_confirmed, max_evidence=settings.answer_max_evidence, max_turns=settings.max_conversation_turns,
    )
    if not settings.gemini_paid_tier_confirmed:
        log.warning("GEMINI_PAID_TIER_CONFIRMED is false: FAQ content will NOT be sent to Gemini; answers that need FAQ evidence are refused")
    return ChatPipeline(
        sessions=build_session_manager(settings), understanding=understanding, retriever=retriever,
        gate=RelevanceGate(settings.relevance_max_distance), answers=answers, fallbacks=fallbacks, max_evidence=settings.answer_max_evidence,
    )


def _warn_if_index_is_older_than_snapshot(settings: Settings, retriever) -> None:
    try:
        snapshot = load_snapshot(settings.faq_snapshot)
    except SnapshotError:
        log.warning("the FAQ snapshot is unreadable; cannot confirm the index is current")
        return
    if snapshot is not None and retriever.fingerprint != records_fingerprint(snapshot.records):
        log.warning("the retrieval index does not match the current FAQ snapshot: run scripts/ingest_faq.py and restart the backend")
