"""Command-line entry point for FAQ ingestion.

Run through scripts/ingest_faq.py. Exit code 0 = success, 1 = validation failed.
Prints counts, row numbers and FAQIDs only, never FAQ question/answer text.
"""
import argparse
import sys
from pathlib import Path

from app.config import get_settings
from app.ingestion.service import IngestionReport, run_ingestion


def _print_report(report: IngestionReport) -> None:
    mode = "CHECK ONLY (nothing written)" if report.dry_run else "INGEST"
    print(f"FAQ ingestion [{mode}]: {report.source_file}")
    print(f"  Result:               {'SUCCESS' if report.ok else 'FAILED'}")
    print(f"  Data rows read:       {report.data_rows_read}")
    print(f"  Valid records:        {report.records_valid}")
    print(f"  Blank rows skipped:   {report.blank_rows_skipped}")
    print(f"  Errors / warnings:    {report.error_count} / {report.warning_count}")
    if report.diff is not None:
        d = report.diff
        print(f"  Versus previous:      {len(d.added)} added, {len(d.modified)} modified, {len(d.removed)} removed, {len(d.unchanged)} unchanged")
        for label, ids in (("added", d.added), ("modified", d.modified), ("removed", d.removed)):
            if ids:
                shown = ", ".join(ids[:20]) + (f" ... (+{len(ids) - 20} more)" if len(ids) > 20 else "")
                print(f"    {label}: {shown}")
    if report.ok:
        if report.snapshot_written:
            print(f"  Snapshot:             written to {report.snapshot_path}")
        elif report.dry_run:
            print("  Snapshot:             not written (check only)")
        else:
            print("  Snapshot:             unchanged (no differences from the existing snapshot)")
    else:
        print("  Snapshot:             NOT modified. The previous valid snapshot (if any) is untouched.")
    for issue in report.issues:
        where = f"row {issue.row}" if issue.row is not None else "file"
        print(f"  [{issue.severity.value.upper()}] {where}: {issue.message}")


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Validate the FAQ Excel file and update the validated FAQ snapshot.")
    parser.add_argument("--source", type=Path, default=settings.faq_file, help="Excel FAQ file (default: FAQ_FILE_PATH)")
    parser.add_argument("--snapshot", type=Path, default=settings.faq_snapshot, help="Snapshot output (default: FAQ_SNAPSHOT_PATH)")
    parser.add_argument("--check", action="store_true", help="Validate only; write nothing")
    args = parser.parse_args(argv)

    report = run_ingestion(args.source, args.snapshot, dry_run=args.check)
    _print_report(report)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
