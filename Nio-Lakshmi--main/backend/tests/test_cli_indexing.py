from pathlib import Path

import pytest

from app.config import Settings
from app.ingestion import cli
from app.retrieval import FAQVectorStore


@pytest.fixture
def cfg(tmp_path, make_xlsx, good_rows):
    source = make_xlsx(good_rows, name="faq.xlsx")
    settings = Settings(
        faq_file_path=str(source),
        faq_snapshot_path=str(tmp_path / "data" / "snap.json"),
        chroma_persist_directory=str(tmp_path / "chroma"),
        chroma_collection_name="cli_test",
        bm25_index_path=str(tmp_path / "bm25.json"),
    )
    return settings, source


def store_for(s: Settings) -> FAQVectorStore:
    return FAQVectorStore(s.chroma_directory, s.chroma_collection_name)


def run(s, *args):
    return cli.main(list(args), settings=s)


def test_ingest_builds_snapshot_and_index_then_is_up_to_date(cfg, capsys):
    s, _ = cfg
    assert run(s) == 0
    out = capsys.readouterr().out
    assert "rebuilt" in out and "384-dim" in out
    assert store_for(s).info().record_count == 3
    assert run(s) == 0
    assert "already up to date" in capsys.readouterr().out


def test_check_mode_touches_neither_snapshot_nor_index(cfg):
    s, _ = cfg
    assert run(s, "--check") == 0
    assert not s.faq_snapshot.exists() and not s.chroma_directory.exists()


def test_skip_index_writes_snapshot_only(cfg):
    s, _ = cfg
    assert run(s, "--skip-index") == 0
    assert s.faq_snapshot.exists() and not s.chroma_directory.exists()


def test_updated_excel_updates_index(cfg, make_xlsx, good_rows):
    s, source = cfg
    run(s)
    new = make_xlsx(good_rows[:2] + [["T009", "A brand new synthetic question?", "New answer"]], name="faq.xlsx")
    assert new == source
    assert run(s) == 0
    ids = sorted(h.faq_id for h in store_for(s).search([0.0] * 383 + [1.0], 10))
    assert ids == ["T001", "T002", "T009"]


def test_invalid_excel_leaves_snapshot_and_index_untouched(cfg, make_xlsx, capsys):
    s, source = cfg
    run(s)
    snap_before, info_before = s.faq_snapshot.read_bytes(), store_for(s).info()
    make_xlsx([["T1", "q?", "a"], ["T1", "dup?", "b"]], name="faq.xlsx")
    assert run(s) == 1
    assert s.faq_snapshot.read_bytes() == snap_before
    assert store_for(s).info() == info_before


def test_index_failure_returns_error_and_next_run_recovers(cfg, monkeypatch, capsys):
    s, _ = cfg
    from app.retrieval import EmbeddingModelError
    import app.retrieval as r

    real = r.EmbeddingModel

    def broken(*a, **k):
        raise EmbeddingModelError("model unavailable (simulated)")

    monkeypatch.setattr(r, "EmbeddingModel", broken)
    assert run(s) == 1
    out = capsys.readouterr().out
    assert "FAILED" in out and "model unavailable" in out
    assert s.faq_snapshot.exists() and store_for(s).info() is None  # snapshot kept, no half index
    monkeypatch.setattr(r, "EmbeddingModel", real)
    assert run(s) == 0  # snapshot unchanged, but the index is rebuilt because it was missing
    assert store_for(s).info().record_count == 3


def test_force_reindex(cfg, capsys):
    s, _ = cfg
    run(s)
    capsys.readouterr()
    assert run(s, "--force-reindex") == 0
    assert "rebuilt" in capsys.readouterr().out
    assert store_for(s).info().record_count == 3


def test_output_never_prints_faq_text(cfg, capsys):
    s, _ = cfg
    run(s)
    assert "Synthetic answer" not in capsys.readouterr().out


def test_ingest_builds_the_keyword_index_too(cfg, capsys):
    s, _ = cfg
    assert run(s) == 0
    out = capsys.readouterr().out
    assert "Keyword (BM25) index: rebuilt: 3 FAQs" in out
    assert s.bm25_index_file.exists()
    assert run(s) == 0
    assert "Keyword (BM25) index: already up to date" in capsys.readouterr().out


def test_check_and_skip_index_do_not_create_the_keyword_index(cfg):
    s, _ = cfg
    run(s, "--check")
    run(s, "--skip-index")
    assert not s.bm25_index_file.exists()


def test_invalid_excel_leaves_keyword_index_untouched(cfg, make_xlsx):
    s, _ = cfg
    run(s)
    before = s.bm25_index_file.read_bytes()
    make_xlsx([["T1", "q?", None]], name="faq.xlsx")
    assert run(s) == 1
    assert s.bm25_index_file.read_bytes() == before
