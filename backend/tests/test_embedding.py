import numpy as np
import pytest

from app.retrieval import EmbeddingModel, EmbeddingModelError, prepare_text
from app.retrieval.embedding import EXPECTED_DIMENSION


def test_model_identity_and_dimension(embedder):
    assert embedder.dimension == EXPECTED_DIMENSION == 384
    assert embedder.model_name == "sentence-transformers/all-MiniLM-L6-v2"
    assert len(embedder.revision) == 40


def test_embedding_shape_dtype_and_normalisation(embedder):
    v = embedder.embed_texts(["hello world", "another sentence"])
    assert v.shape == (2, 384) and v.dtype == np.float32
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-4)


def test_embedding_is_deterministic(embedder):
    a = embedder.embed_texts(["What types of loans are available?"])
    b = embedder.embed_texts(["What types of loans are available?"])
    assert np.allclose(a, b, atol=1e-6)


def test_batch_and_single_embeddings_agree(embedder):
    texts = [f"question number {i}?" for i in range(70)]  # larger than the internal batch size
    batch = embedder.embed_texts(texts)
    assert batch.shape == (70, 384)
    single = embedder.embed_texts([texts[41]])
    assert np.allclose(batch[41], single[0], atol=1e-5)


def test_similar_text_is_closer_than_unrelated_text(embedder):
    q, near, far = embedder.embed_texts(["How do I reset my password?", "I forgot my password, how can I change it?", "Office opening hours on Sunday"])
    assert float(q @ near) > float(q @ far)


def test_whitespace_preprocessing_makes_equivalent_text_identical(embedder):
    a, b = embedder.embed_texts(["How  do I\n reset   my password? ", "How do I reset my password?"])
    assert np.allclose(a, b, atol=1e-6)
    assert prepare_text("  a \t b\n\nc ") == "a b c"


def test_empty_text_is_rejected(embedder):
    for bad in ("", "   ", "\n\t"):
        with pytest.raises(ValueError):
            embedder.embed_texts([bad])
    with pytest.raises(ValueError):
        embedder.embed_texts(["ok", " "])


def test_non_english_text_embeds_without_error(embedder):
    v = embedder.embed_texts(["మీ దగ్గర ఏ ఏ ప్రొడక్ట్స్ ఉన్నాయి?", "आपके पास कौन-कौन से प्रोडक्ट हैं?"])
    assert v.shape == (2, 384) and np.isfinite(v).all()


def test_unknown_model_raises_clear_error():
    with pytest.raises(EmbeddingModelError):
        EmbeddingModel("sentence-transformers/this-model-does-not-exist-xyz", "main")


def test_unknown_revision_raises_clear_error():
    with pytest.raises(EmbeddingModelError):
        EmbeddingModel("sentence-transformers/all-MiniLM-L6-v2", "0" * 40)


def test_wrong_dimension_model_is_rejected(monkeypatch):
    class FakeST:
        def __init__(self, *a, **k): ...
        def get_embedding_dimension(self): return 768

    monkeypatch.setattr("app.retrieval.embedding.SentenceTransformer", FakeST)
    with pytest.raises(EmbeddingModelError, match="768"):
        EmbeddingModel("x/y", "z")
