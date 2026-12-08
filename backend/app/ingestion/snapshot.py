"""Validated FAQ snapshot: the protected, last-known-good copy of the FAQ data.

Phase 3 builds the retrieval index from this snapshot. It is written atomically
and only after a fully successful validation, so a failed ingestion can never
replace or truncate the previous good snapshot.
"""
import json
import os
import tempfile
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.ingestion.models import FAQRecord

SCHEMA_VERSION = 1


class SnapshotError(Exception):
    """The existing snapshot file exists but cannot be read or is invalid."""


class Snapshot(BaseModel):
    schema_version: int = SCHEMA_VERSION
    source_file: str
    source_sha256: str
    ingested_at: str
    record_count: int
    records: list[FAQRecord]


class SnapshotDiff(BaseModel):
    added: list[str]
    removed: list[str]
    modified: list[str]
    unchanged: list[str]

    @property
    def has_changes(self) -> bool:
        return bool(self.added or self.removed or self.modified)


def load_snapshot(path: Path) -> Snapshot | None:
    """Return the snapshot, or None if the file does not exist. Raises SnapshotError if unusable."""
    if not path.exists():
        return None
    try:
        snapshot = Snapshot.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValidationError, ValueError) as exc:
        raise SnapshotError(f"Existing snapshot at {path} is unreadable: {type(exc).__name__}") from exc
    if snapshot.schema_version != SCHEMA_VERSION or snapshot.record_count != len(snapshot.records):
        raise SnapshotError(f"Existing snapshot at {path} is inconsistent or has an unsupported schema version.")
    return snapshot


def write_snapshot(path: Path, snapshot: Snapshot) -> None:
    """Atomically write the snapshot (temp file in the same directory, fsync, os.replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        # Clean up the temp file, then re-raise: the original error must not be hidden.
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def diff_records(old: list[FAQRecord], new: list[FAQRecord]) -> SnapshotDiff:
    old_by_id = {r.faq_id: r for r in old}
    new_by_id = {r.faq_id: r for r in new}
    added = [i for i in new_by_id if i not in old_by_id]
    removed = [i for i in old_by_id if i not in new_by_id]
    modified = [i for i in new_by_id if i in old_by_id and new_by_id[i] != old_by_id[i]]
    unchanged = [i for i in new_by_id if i in old_by_id and new_by_id[i] == old_by_id[i]]
    return SnapshotDiff(added=added, removed=removed, modified=modified, unchanged=unchanged)
