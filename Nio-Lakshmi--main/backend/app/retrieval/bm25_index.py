"""BM25 keyword index over the FAQ *questions* (rank-bm25, BM25Okapi, library default parameters).

- Built during ingestion: the tokenised questions are persisted as JSON (no pickle, so loading never
  executes stored data). BM25 statistics are recomputed from those tokens on load (milliseconds).
- A FAQ counts as a keyword match only if it shares at least one token with the query. The BM25 score
  is used only to rank matches. This matters because BM25Okapi returns zero or even negative scores
  for genuinely matching terms on very small corpora (verified with rank-bm25 0.2.2), so "score > 0"
  would wrongly drop real matches.
- Ties are broken by corpus order (the order of the FAQ records), so results are deterministic.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from rank_bm25 import BM25Okapi

from app.fsutil import atomic_write_text
from app.ingestion.models import FAQRecord
from app.retrieval.errors import IndexBuildError, IndexNotReadyError
from app.retrieval.fingerprint import records_fingerprint
from app.retrieval.text import TOKENIZER_ID, tokenize

FORMAT_VERSION = 1


class KeywordCandidate(BaseModel):
    model_config = ConfigDict(frozen=True)

    faq_id: str
    question: str
    answer: str
    bm25_score: float = Field(description="Raw BM25Okapi score. Only meaningful for ordering within one query.")
    rank: int = Field(description="1-based position in the keyword result list.")
    matched_terms: list[str]


class _Document(BaseModel):
    faq_id: str
    question: str
    answer: str
    tokens: list[str]


class _StoredIndex(BaseModel):
    format_version: int
    tokenizer: str
    fingerprint: str
    built_at: str
    documents: list[_Document]


class BM25Info(BaseModel):
    fingerprint: str
    document_count: int
    built_at: str
    tokenizer: str


class BM25Index:
    def __init__(self, stored: _StoredIndex) -> None:
        self._stored = stored
        self._tokens = [d.tokens for d in stored.documents]
        self._token_sets = [set(t) for t in self._tokens]
        self._bm25 = BM25Okapi(self._tokens)

    # ---- construction ----
    @classmethod
    def build(cls, records: Sequence[FAQRecord]) -> "BM25Index":
        if not records:
            raise IndexBuildError("Refusing to build a BM25 index from zero records.")
        ids = [r.faq_id for r in records]
        if len(set(ids)) != len(ids):
            raise IndexBuildError("Duplicate FAQIDs in the records to index.")
        documents = [_Document(faq_id=r.faq_id, question=r.query, answer=r.answer, tokens=tokenize(r.query)) for r in records]
        if not any(d.tokens for d in documents):
            raise IndexBuildError("None of the FAQ questions contains any searchable word.")
        stored = _StoredIndex(
            format_version=FORMAT_VERSION,
            tokenizer=TOKENIZER_ID,
            fingerprint=records_fingerprint(list(records)),
            built_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            documents=documents,
        )
        return cls(stored)

    def save(self, path: Path) -> None:
        atomic_write_text(path, self._stored.model_dump_json(indent=1))

    @classmethod
    def load(cls, path: Path) -> "BM25Index":
        """Load and integrity-check a persisted index. Raises IndexNotReadyError if missing or unusable."""
        if not path.exists():
            raise IndexNotReadyError(f"No BM25 index at {path}. Run the FAQ ingestion command first.")
        try:
            stored = _StoredIndex.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValidationError, ValueError) as exc:
            raise IndexNotReadyError(f"BM25 index at {path} is unreadable ({type(exc).__name__}); rebuild it.") from exc
        if stored.format_version != FORMAT_VERSION or stored.tokenizer != TOKENIZER_ID:
            raise IndexNotReadyError(f"BM25 index at {path} uses an unsupported format or tokenizer; rebuild it.")
        records = [FAQRecord(faq_id=d.faq_id, query=d.question, answer=d.answer) for d in stored.documents]
        if records_fingerprint(records) != stored.fingerprint:
            raise IndexNotReadyError(f"BM25 index at {path} fails its integrity check; rebuild it.")
        if any(d.tokens != tokenize(d.question) for d in stored.documents):
            raise IndexNotReadyError(f"BM25 index at {path} tokens do not match its questions; rebuild it.")
        if not any(d.tokens for d in stored.documents):
            raise IndexNotReadyError(f"BM25 index at {path} contains no searchable words; rebuild it.")
        return cls(stored)

    # ---- info ----
    @property
    def fingerprint(self) -> str:
        return self._stored.fingerprint

    def info(self) -> BM25Info:
        s = self._stored
        return BM25Info(fingerprint=s.fingerprint, document_count=len(s.documents), built_at=s.built_at, tokenizer=s.tokenizer)

    # ---- search ----
    def search(self, query: str, top_k: int = 10) -> list[KeywordCandidate]:
        """Return up to `top_k` FAQs sharing at least one word with `query`, best BM25 score first."""
        if top_k < 1:
            raise ValueError("top_k must be at least 1.")
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        wanted = set(query_tokens)
        scores = self._bm25.get_scores(query_tokens)
        matches = [i for i, tokens in enumerate(self._token_sets) if wanted & tokens]
        matches.sort(key=lambda i: (-float(scores[i]), i))
        results = []
        for rank, i in enumerate(matches[:top_k], start=1):
            doc = self._stored.documents[i]
            results.append(
                KeywordCandidate(
                    faq_id=doc.faq_id,
                    question=doc.question,
                    answer=doc.answer,
                    bm25_score=float(scores[i]),
                    rank=rank,
                    matched_terms=sorted(wanted & self._token_sets[i]),
                )
            )
        return results
