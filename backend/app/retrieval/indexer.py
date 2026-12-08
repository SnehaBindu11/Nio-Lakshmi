"""Ensure the retrieval index matches the validated FAQ snapshot."""
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.ingestion.models import FAQRecord
from app.retrieval.bm25_index import BM25Index, BM25Info
from app.retrieval.embedding import Embedder
from app.retrieval.errors import IndexNotReadyError
from app.retrieval.fingerprint import records_fingerprint
from app.retrieval.models import IndexInfo
from app.retrieval.vector_store import FAQVectorStore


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


class Bm25Outcome(BaseModel):
    action: Literal["built", "up_to_date"]
    info: BM25Info


class IndexesOutcome(BaseModel):
    chroma: IndexOutcome
    bm25: Bm25Outcome


def ensure_indexes(records: list[FAQRecord], store: FAQVectorStore, embedder: Embedder, bm25_path: Path, force: bool = False) -> IndexesOutcome:
    """Bring BOTH indexes in line with the records. ChromaDB first (the expensive step), then BM25.

    If the second step fails the indexes disagree; the retriever detects that and refuses to start, and
    re-running ingestion repairs it because each index is checked against the fingerprint separately.
    """
    chroma = ensure_index(records, store, embedder, force=force)
    fingerprint = records_fingerprint(records)
    if not force:
        try:
            existing = BM25Index.load(bm25_path)
            if existing.fingerprint == fingerprint:
                return IndexesOutcome(chroma=chroma, bm25=Bm25Outcome(action="up_to_date", info=existing.info()))
        except IndexNotReadyError:
            pass  # missing, corrupt or outdated format: derived data, safe to rebuild
    fresh = BM25Index.build(records)
    fresh.save(bm25_path)
    return IndexesOutcome(chroma=chroma, bm25=Bm25Outcome(action="built", info=fresh.info()))
