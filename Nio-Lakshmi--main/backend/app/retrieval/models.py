from pydantic import BaseModel, ConfigDict, Field


class SemanticCandidate(BaseModel):
    """One semantic-search hit. question/answer are the original FAQ text, unmodified."""

    model_config = ConfigDict(frozen=True)

    faq_id: str
    question: str
    answer: str
    distance: float = Field(description="Cosine distance from ChromaDB (0 = identical direction, 2 = opposite).")
    similarity: float = Field(description="1 - distance (cosine similarity).")
    rank: int = Field(description="1-based position in the semantic result list.")


class IndexInfo(BaseModel):
    """What the persisted collection says about itself."""

    collection_name: str
    record_count: int
    fingerprint: str
    embedding_model: str
    embedding_revision: str
    dimension: int
    space: str
    built_at: str
