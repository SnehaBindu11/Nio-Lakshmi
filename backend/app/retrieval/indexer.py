"""Ensure the retrieval index matches the validated FAQ snapshot."""
import hashlib
import json
from typing import Literal

from pydantic import BaseModel

from app.ingestion.models import FAQRecord
from app.retrieval.embedding import Embedder
from app.retrieval.models import IndexInfo
from app.retrieval.vector_store import FAQVectorStore


def records_fingerprint(records: list[FAQRecord]) -> str:
    """Stable hash of the FAQ content (ids, questions, answers), independent of the Excel file bytes."""
    payload = json.dumps([[r.faq_id, r.query, r.answer] for r in records], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class IndexOutcome(BaseModel):
    action: Literal["built", "up_to_date"]
    info: IndexInfo


def ensure_index(records: list[FAQRecord], store: FAQVectorStore, embedder: Embedder, force: bool = False) -> IndexOutcome:
    """Build the index only when it is missing, stale, or built with a different model. Never on a chat request."""
    fingerprint = records_fingerprint(records)
    if not force and store.is_current(fingerprint, embedder):
        info = store.info()
        if info is None:  # pragma: no cover - is_current implies an index exists
            raise RuntimeError("Index vanished between checks.")
        return IndexOutcome(action="up_to_date", info=info)
    return IndexOutcome(action="built", info=store.build(records, fingerprint, embedder))
