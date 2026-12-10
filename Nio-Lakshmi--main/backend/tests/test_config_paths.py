from pathlib import Path

from app.config import BACKEND_DIR, Settings


def test_relative_paths_resolve_against_backend_dir_not_cwd(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    s = Settings(faq_file_path="../data/FAQ.xlsx", faq_snapshot_path="../data/faq_snapshot.json")
    assert s.faq_file == (BACKEND_DIR / "../data/FAQ.xlsx").resolve()
    assert s.faq_snapshot.name == "faq_snapshot.json"


def test_absolute_paths_are_kept(tmp_path):
    s = Settings(faq_file_path=str(tmp_path / "x.xlsx"))
    assert s.faq_file == Path(tmp_path / "x.xlsx")


def test_phase3_defaults_and_collection_name_validation():
    import pytest
    from pydantic import ValidationError

    s = Settings()
    assert s.embedding_model_name == "sentence-transformers/all-MiniLM-L6-v2"
    assert len(s.embedding_model_revision) == 40 and s.retrieval_top_k == 10 and s.chroma_collection_name == "faq"
    for bad in ("t", "ab", "_faq", "faq_", "has space", "x" * 500):
        with pytest.raises(ValidationError):
            Settings(chroma_collection_name=bad)
    assert Settings(chroma_collection_name="faq_v2.test-1").chroma_collection_name == "faq_v2.test-1"
    with pytest.raises(ValidationError):
        Settings(retrieval_top_k=0)
