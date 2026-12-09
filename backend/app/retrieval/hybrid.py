"""Hybrid retrieval: semantic (ChromaDB) + keyword (BM25), fused with RRF."""
from pydantic import BaseModel

from app.config import Settings
from app.retrieval.bm25_index import BM25Index, KeywordCandidate
from app.retrieval.embedding import Embedder
from app.retrieval.errors import IndexNotReadyError
from app.retrieval.fusion import FusedCandidate, reciprocal_rank_fusion
from app.retrieval.models import SemanticCandidate
from app.retrieval.vector_store import FAQVectorStore


class HybridResult(BaseModel):
    """Everything retrieval produced for one query, kept inspectable for testing and the relevance gate."""

    query: str
    semantic: list[SemanticCandidate]
    keyword: list[KeywordCandidate]
    fused: list[FusedCandidate]


class HybridRetriever:
    def __init__(self, store: FAQVectorStore, bm25: BM25Index, embedder: Embedder, rrf_k: int = 60, top_k: int = 10) -> None:
        # Refuse to run on mismatched indexes: they must come from the same FAQ content and model.
        if not store.is_current(bm25.fingerprint, embedder):
            raise IndexNotReadyError(
                "The ChromaDB index and the BM25 index were not built from the same FAQ content "
                "and embedding model. Run the FAQ ingestion command."
            )
        self._store, self._bm25, self._embedder = store, bm25, embedder
        self.fingerprint = bm25.fingerprint  # content hash both indexes were built from
        self.rrf_k, self.top_k = rrf_k, top_k

    def retrieve(self, normalized_query: str) -> HybridResult:
        """Run both retrievers on the same English normalized query and fuse the results."""
        if not normalized_query or not normalized_query.strip():
            raise ValueError("The query must not be empty.")
        vector = self._embedder.embed_texts([normalized_query])[0]
        semantic = self._store.search(vector, self.top_k)
        keyword = self._bm25.search(normalized_query, self.top_k)
        return HybridResult(
            query=normalized_query,
            semantic=semantic,
            keyword=keyword,
            fused=reciprocal_rank_fusion(semantic, keyword, k=self.rrf_k),
        )


def load_hybrid_retriever(settings: Settings, embedder: Embedder) -> HybridRetriever:
    """Open the persisted indexes (no rebuilding). Raises IndexNotReadyError if missing or inconsistent."""
    store = FAQVectorStore(settings.chroma_directory, settings.chroma_collection_name)
    if store.info() is None:
        raise IndexNotReadyError("No ChromaDB index exists. Run the FAQ ingestion command.")
    bm25 = BM25Index.load(settings.bm25_index_file)
    return HybridRetriever(store, bm25, embedder, rrf_k=settings.rrf_k, top_k=settings.retrieval_top_k)
