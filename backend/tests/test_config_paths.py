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
