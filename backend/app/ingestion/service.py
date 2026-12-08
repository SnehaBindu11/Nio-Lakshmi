"""Ingestion orchestration: validate the Excel file, then (only on success) update the snapshot."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel

from app.ingestion.excel_reader import read_faq_workbook
from app.ingestion.models import IngestionResult, Issue, IssueCode, Severity
from app.ingestion.snapshot import (
    Snapshot,
    SnapshotDiff,
    SnapshotError,
    diff_records,
    load_snapshot,
    write_snapshot,
)


class IngestionReport(BaseModel):
    ok: bool
    dry_run: bool
    source_file: str
    records_valid: int
    data_rows_read: int
    blank_rows_skipped: int
    snapshot_path: str
    snapshot_written: bool
    previous_snapshot_status: str  # "none" | "present" | "unreadable"
    diff: SnapshotDiff | None
    issues: list[Issue]

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity is Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity is Severity.WARNING)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_ingestion(source: Path, snapshot_path: Path, dry_run: bool = False) -> IngestionReport:
    result: IngestionResult = read_faq_workbook(source)
    issues = list(result.issues)

    previous: Snapshot | None = None
    previous_status = "none"
    try:
        previous = load_snapshot(snapshot_path)
        previous_status = "present" if previous else "none"
    except SnapshotError as exc:
        previous_status = "unreadable"
        issues.append(Issue(severity=Severity.WARNING, code=IssueCode.UNREADABLE_FILE, message=str(exc)))

    diff: SnapshotDiff | None = None
    written = False
    if result.ok:
        diff = diff_records(previous.records if previous else [], result.records)
        needs_write = previous is None or diff.has_changes or previous_status == "unreadable"
        if needs_write and not dry_run:
            write_snapshot(
                snapshot_path,
                Snapshot(
                    source_file=result.source_file,
                    source_sha256=_sha256(Path(source)),
                    ingested_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    record_count=len(result.records),
                    records=result.records,
                ),
            )
            written = True
    # On any error nothing is written: the previous snapshot stays exactly as it was.

    return IngestionReport(
        ok=result.ok,
        dry_run=dry_run,
        source_file=result.source_file,
        records_valid=len(result.records),
        data_rows_read=result.data_rows_read,
        blank_rows_skipped=result.blank_rows_skipped,
        snapshot_path=str(snapshot_path),
        snapshot_written=written,
        previous_snapshot_status=previous_status,
        diff=diff,
        issues=issues,
    )
