"""ChromaDB-backed semantic index of FAQ questions.

Design decisions (all verified against chromadb 1.5.9, see docs):
- Vectors are computed by MiniLM and passed in explicitly. `embedding_function=None` is mandatory on
  every collection call, otherwise ChromaDB would silently use its own default model.
- Only the FAQ *question* is embedded. The original answer is stored as metadata and returned verbatim.
- Cosine distance is configured explicitly (MiniLM output is L2-normalised).
- ChromaDB silently ignores an `add` for an existing ID, so duplicate safety comes from building a
  brand-new collection each time, verifying it, and only then swapping it in. A failed build or
  verification leaves the previous collection untouched.
- Nothing here rebuilds the index implicitly; building is an explicit ingestion-time action.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

import chromadb
import numpy as np
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from chromadb.config import Settings as ChromaSettings
from chromadb.errors import NotFoundError

from app.ingestion.models import FAQRecord
from app.retrieval.embedding import Embedder
from app.retrieval.errors import IndexBuildError, IndexNotReadyError
from app.retrieval.models import IndexInfo, SemanticCandidate

SPACE = "cosine"
BUILD_BATCH_SIZE = 64


class FAQVectorStore:
    def __init__(self, persist_directory: Path, collection_name: str) -> None:
        self.persist_directory = Path(persist_directory)
        self.collection_name = collection_name
        self._building_name = f"{collection_name}__building"
        self._previous_name = f"{collection_name}__previous"
        self._client: ClientAPI | None = None

    # ---- plumbing ----
    def _get_client(self) -> ClientAPI:
        if self._client is None:
            self.persist_directory.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(self.persist_directory),
                settings=ChromaSettings(anonymized_telemetry=False, allow_reset=False),
            )
        return self._client

    def _open(self, name: str) -> Collection | None:
        try:
            return self._get_client().get_collection(name, embedding_function=None)
        except NotFoundError:
            return None

    def _drop_if_exists(self, name: str) -> None:
        try:
            self._get_client().delete_collection(name)
        except NotFoundError:
            pass

    # ---- status ----
    def info(self) -> IndexInfo | None:
        """Metadata of the live collection, or None if no index has been built."""
        collection = self._open(self.collection_name)
        if collection is None:
            return None
        meta = collection.metadata or {}
        try:
            return IndexInfo(
                collection_name=self.collection_name,
                record_count=collection.count(),
                fingerprint=str(meta["fingerprint"]),
                embedding_model=str(meta["embedding_model"]),
                embedding_revision=str(meta["embedding_revision"]),
                dimension=int(meta["dimension"]),
                space=str(meta["space"]),
                built_at=str(meta["built_at"]),
            )
        except KeyError as exc:
            raise IndexNotReadyError(f"Collection '{self.collection_name}' lacks metadata {exc}; rebuild the index.") from exc

    def is_current(self, fingerprint: str, embedder: Embedder) -> bool:
        """True if the live index was built from exactly these FAQ records with this exact model."""
        info = self.info()
        return (
            info is not None
            and info.fingerprint == fingerprint
            and info.embedding_model == embedder.model_name
            and info.embedding_revision == embedder.revision
            and info.dimension == embedder.dimension
            and info.space == SPACE
        )

    # ---- build ----
    def build(self, records: Sequence[FAQRecord], fingerprint: str, embedder: Embedder, batch_size: int = BUILD_BATCH_SIZE) -> IndexInfo:
        """Build a new index from `records` and swap it in.

        Raises (and leaves any previous index in place) on any failure.
        """
        ids = [r.faq_id for r in records]
        if not records:
            raise IndexBuildError("Refusing to build an index from zero records.")
        if len(set(ids)) != len(ids):
            raise IndexBuildError("Duplicate FAQIDs in the records to index.")

        client = self._get_client()
        self._drop_if_exists(self._building_name)  # leftover from an interrupted earlier build
        metadata = {
            "fingerprint": fingerprint,
            "embedding_model": embedder.model_name,
            "embedding_revision": embedder.revision,
            "dimension": embedder.dimension,
            "space": SPACE,
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        staged = client.create_collection(
            self._building_name,
            configuration={"hnsw": {"space": SPACE}},
            metadata=metadata,
            embedding_function=None,
        )
        try:
            for start in range(0, len(records), batch_size):
                batch = records[start : start + batch_size]
                vectors = embedder.embed_texts([r.query for r in batch])
                if vectors.shape != (len(batch), embedder.dimension):
                    raise IndexBuildError(f"Embedder returned shape {vectors.shape}, expected {(len(batch), embedder.dimension)}.")
                staged.add(
                    ids=[r.faq_id for r in batch],
                    embeddings=vectors,
                    documents=[r.query for r in batch],
                    metadatas=[{"faq_id": r.faq_id, "answer": r.answer} for r in batch],
                )
            self._verify(staged, records)
            self._swap_in(staged)
        except BaseException:
            # Discard the half-built collection, keep the previous index, and surface the original error.
            self._drop_if_exists(self._building_name)
            raise

        info = self.info()
        if info is None:  # pragma: no cover - defensive
            raise IndexBuildError("Index missing immediately after swap.")
        return info

    def _verify(self, staged: Collection, records: Sequence[FAQRecord]) -> None:
        if staged.count() != len(records):
            raise IndexBuildError(f"Staged index has {staged.count()} entries, expected {len(records)}.")
        stored = staged.get(ids=[r.faq_id for r in records], include=["documents", "metadatas"])
        by_id = {i: (d, m) for i, d, m in zip(stored["ids"], stored["documents"], stored["metadatas"])}
        for record in records:
            document, meta = by_id.get(record.faq_id, (None, None))
            if document != record.query or meta is None or meta.get("answer") != record.answer or meta.get("faq_id") != record.faq_id:
                raise IndexBuildError(f"Stored data for {record.faq_id} does not match the validated FAQ record.")

    def _swap_in(self, staged: Collection) -> None:
        live = self._open(self.collection_name)
        self._drop_if_exists(self._previous_name)
        if live is not None:
            live.modify(name=self._previous_name)
        try:
            staged.modify(name=self.collection_name)
        except BaseException:
            if live is not None:  # put the previous index back
                live.modify(name=self.collection_name)
            raise
        self._drop_if_exists(self._previous_name)

    # ---- search ----
    def search(self, query_embedding: Sequence[float], top_k: int = 10) -> list[SemanticCandidate]:
        """Return up to `top_k` nearest FAQ questions (ascending cosine distance)."""
        if top_k < 1:
            raise ValueError("top_k must be at least 1.")
        collection = self._open(self.collection_name)
        if collection is None:
            raise IndexNotReadyError(f"No index named '{self.collection_name}' exists. Run the FAQ ingestion command first.")
        info = self.info()
        vector = np.asarray(query_embedding, dtype=np.float32)
        if info is not None and vector.shape != (info.dimension,):
            raise ValueError(f"Query embedding has shape {vector.shape}; the index expects ({info.dimension},).")
        count = collection.count()
        if count == 0:
            return []
        result = collection.query(
            query_embeddings=[vector],
            n_results=min(top_k, count),
            include=["documents", "metadatas", "distances"],
        )
        candidates = []
        for rank, (faq_id, document, meta, distance) in enumerate(
            zip(result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]), start=1
        ):
            candidates.append(
                SemanticCandidate(
                    faq_id=faq_id,
                    question=document,
                    answer=meta["answer"],
                    distance=float(distance),
                    similarity=1.0 - float(distance),
                    rank=rank,
                )
            )
        return candidates
