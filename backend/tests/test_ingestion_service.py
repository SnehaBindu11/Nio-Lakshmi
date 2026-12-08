import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.ingestion import run_ingestion
from app.ingestion import snapshot as snapshot_module
from app.ingestion.snapshot import SnapshotError, load_snapshot


@pytest.fixture
def snap(tmp_path: Path) -> Path:
    return tmp_path / "out" / "faq_snapshot.json"


def leftovers(snap: Path) -> list[str]:
    return [p.name for p in snap.parent.glob("*.tmp")] if snap.parent.exists() else []


def test_first_ingestion_writes_snapshot(make_xlsx, good_rows, snap):
    report = run_ingestion(make_xlsx(good_rows), snap)
    assert report.ok and report.snapshot_written and report.records_valid == 3
    assert report.previous_snapshot_status == "none"
    stored = load_snapshot(snap)
    assert stored.record_count == 3 and [r.faq_id for r in stored.records] == ["T001", "T002", "T003"]
    assert len(stored.source_sha256) == 64
    assert leftovers(snap) == []


def test_snapshot_preserves_original_text_exactly(make_xlsx, snap):
    rows = [["T1", "మీ దగ్గర?", "  keep\nspaces  ₹1,50,000 NA"]]
    run_ingestion(make_xlsx(rows), snap)
    stored = load_snapshot(snap)
    assert stored.records[0].query == rows[0][1] and stored.records[0].answer == rows[0][2]
    assert "మీ దగ్గర" in snap.read_text(encoding="utf-8")  # not \u-escaped


def test_repeated_ingestion_is_idempotent_and_does_not_rewrite(make_xlsx, good_rows, snap):
    source = make_xlsx(good_rows)
    run_ingestion(source, snap)
    before_bytes, before_mtime = snap.read_bytes(), snap.stat().st_mtime_ns
    report = run_ingestion(source, snap)
    assert report.ok and not report.snapshot_written
    assert len(report.diff.unchanged) == 3 and not report.diff.has_changes
    assert snap.read_bytes() == before_bytes and snap.stat().st_mtime_ns == before_mtime


def test_updated_faq_records_are_detected_and_written(make_xlsx, good_rows, snap):
    run_ingestion(make_xlsx(good_rows, name="v1.xlsx"), snap)
    v2 = [good_rows[0], ["T002", "Synthetic question two?", "CHANGED answer"], ["T004", "New synthetic?", "New"]]
    report = run_ingestion(make_xlsx(v2, name="v2.xlsx"), snap)
    assert report.snapshot_written
    assert report.diff.added == ["T004"] and report.diff.removed == ["T003"]
    assert report.diff.modified == ["T002"] and report.diff.unchanged == ["T001"]
    stored = load_snapshot(snap)
    assert {r.faq_id: r.answer for r in stored.records}["T002"] == "CHANGED answer"
    assert stored.source_file == "v2.xlsx"
    assert leftovers(snap) == []


def test_failed_ingestion_leaves_previous_snapshot_untouched(make_xlsx, good_rows, snap):
    run_ingestion(make_xlsx(good_rows, name="good.xlsx"), snap)
    before = snap.read_bytes()
    broken = make_xlsx([["T1", "q?", "a"], ["T1", "dup?", "b"], ["T9", None, "c"]], name="bad.xlsx")
    report = run_ingestion(broken, snap)
    assert not report.ok and not report.snapshot_written and report.diff is None
    assert report.error_count == 3
    assert snap.read_bytes() == before
    assert leftovers(snap) == []


@pytest.mark.parametrize("kind", ["missing", "garbage", "empty_header"])
def test_other_failures_never_touch_existing_snapshot(make_xlsx, good_rows, snap, tmp_path, kind):
    run_ingestion(make_xlsx(good_rows, name="good.xlsx"), snap)
    before = snap.read_bytes()
    if kind == "missing":
        bad = tmp_path / "nope.xlsx"
    elif kind == "garbage":
        bad = tmp_path / "garbage.xlsx"
        bad.write_text("garbage")
    else:
        bad = make_xlsx([], name="hdr.xlsx")
    assert not run_ingestion(bad, snap).ok
    assert snap.read_bytes() == before


def test_failed_first_ingestion_creates_no_snapshot(make_xlsx, snap):
    report = run_ingestion(make_xlsx([["T1", "q?", None]]), snap)
    assert not report.ok and not snap.exists()


def test_dry_run_writes_nothing(make_xlsx, good_rows, snap):
    report = run_ingestion(make_xlsx(good_rows), snap, dry_run=True)
    assert report.ok and report.dry_run and not report.snapshot_written
    assert not snap.exists() and not snap.parent.exists()


def test_dry_run_does_not_change_existing_snapshot(make_xlsx, good_rows, snap):
    run_ingestion(make_xlsx(good_rows, name="v1.xlsx"), snap)
    before = snap.read_bytes()
    changed = make_xlsx([["T1", "q?", "different"]], name="v2.xlsx")
    report = run_ingestion(changed, snap, dry_run=True)
    assert report.ok and report.diff.has_changes and not report.snapshot_written
    assert snap.read_bytes() == before


def test_corrupt_previous_snapshot_reported_and_replaced_on_success(make_xlsx, good_rows, snap):
    snap.parent.mkdir(parents=True)
    snap.write_text("{ not json")
    report = run_ingestion(make_xlsx(good_rows), snap)
    assert report.ok and report.snapshot_written and report.previous_snapshot_status == "unreadable"
    assert report.warning_count == 1
    assert any(i.severity.value == "warning" and "unreadable" in i.message for i in report.issues)
    assert load_snapshot(snap).record_count == 3


def test_corrupt_previous_snapshot_not_replaced_when_new_file_invalid(make_xlsx, snap):
    snap.parent.mkdir(parents=True)
    snap.write_text("{ not json")
    report = run_ingestion(make_xlsx([["T1", "q?", None]]), snap)
    assert not report.ok and snap.read_text() == "{ not json"


def test_inconsistent_snapshot_is_rejected(snap):
    snap.parent.mkdir(parents=True)
    snap.write_text(json.dumps({"schema_version": 1, "source_file": "x", "source_sha256": "0" * 64,
                                "ingested_at": "t", "record_count": 5, "records": []}))
    with pytest.raises(SnapshotError):
        load_snapshot(snap)


def test_write_failure_keeps_old_snapshot_and_cleans_temp(make_xlsx, good_rows, snap, monkeypatch):
    run_ingestion(make_xlsx(good_rows, name="v1.xlsx"), snap)
    before = snap.read_bytes()

    def boom(*args, **kwargs):
        raise OSError("disk full (simulated)")

    monkeypatch.setattr(snapshot_module.os, "replace", boom)
    with pytest.raises(OSError):  # the failure is surfaced, not hidden
        run_ingestion(make_xlsx([["T1", "q?", "changed"]], name="v2.xlsx"), snap)
    assert snap.read_bytes() == before
    assert leftovers(snap) == []


def test_report_contains_no_faq_text(make_xlsx, snap):
    report = run_ingestion(make_xlsx([["T1", "SECRET-QUESTION-TEXT?", "SECRET-ANSWER-TEXT"], ["T1", "dup?", "x"]]), snap)
    assert "SECRET" not in report.model_dump_json()


def test_cli_wrapper_script_end_to_end(make_xlsx, good_rows, tmp_path):
    root = Path(__file__).resolve().parents[2]
    source, out = make_xlsx(good_rows), tmp_path / "s.json"
    base = [sys.executable, "-I", str(root / "scripts" / "ingest_faq.py"), "--source", str(source), "--snapshot", str(out), "--skip-index"]
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    check = subprocess.run(base + ["--check"], capture_output=True, text=True, env=env)
    assert check.returncode == 0 and "SUCCESS" in check.stdout and not out.exists()
    run = subprocess.run(base, capture_output=True, text=True, env=env)
    assert run.returncode == 0 and "written" in run.stdout and out.exists()
    bad = tmp_path / "bad.xlsx"
    bad.write_text("nope")
    fail = subprocess.run(base[:3] + ["--source", str(bad), "--snapshot", str(out), "--skip-index"], capture_output=True, text=True, env=env)
    assert fail.returncode == 1 and "FAILED" in fail.stdout and "untouched" in fail.stdout
