"""Command-line entry point for FAQ ingestion and re-indexing.

Run through scripts/ingest_faq.py. Exit code 0 = success, 1 = validation or indexing failed.
Prints counts, row numbers and FAQIDs only, never FAQ question/answer text.
"""
import argparse
import sys
from pathlib import Path

from app.config import Settings, get_settings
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


def _update_index(settings: Settings, force: bool) -> bool:
    """Build/refresh the retrieval index from the validated snapshot. Returns True on success."""
    # Imported here so validation-only runs do not pay the cost of loading torch.
    from app.ingestion.snapshot import load_snapshot
    from app.retrieval import EmbeddingModel, FAQVectorStore, RetrievalError, ensure_indexes

    snapshot = load_snapshot(settings.faq_snapshot)
    if snapshot is None:
        print("  Index:                NOT built: no validated snapshot exists.")
        return False
    try:
        embedder = EmbeddingModel(settings.embedding_model_name, settings.embedding_model_revision)
        store = FAQVectorStore(settings.chroma_directory, settings.chroma_collection_name)
        outcome = ensure_indexes(snapshot.records, store, embedder, settings.bm25_index_file, force=force)
    except RetrievalError as exc:
        print(f"  Index:                FAILED: {exc}. The previous index (if any) is untouched.")
        return False
    info = outcome.chroma.info
    verb = "rebuilt" if outcome.chroma.action == "built" else "already up to date"
    print(f"  Semantic index:       {verb}: {info.record_count} FAQs, model {info.embedding_model}@{info.embedding_revision[:8]}, "
          f"{info.dimension}-dim, {info.space}, at {settings.chroma_directory}")
    bm = outcome.bm25
    verb = "rebuilt" if bm.action == "built" else "already up to date"
    print(f"  Keyword (BM25) index: {verb}: {bm.info.document_count} FAQs, tokenizer {bm.info.tokenizer}, at {settings.bm25_index_file}")
    return True


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    parser = argparse.ArgumentParser(description="Validate the FAQ Excel file and update the validated FAQ snapshot.")
    parser.add_argument("--source", type=Path, default=settings.faq_file, help="Excel FAQ file (default: FAQ_FILE_PATH)")
    parser.add_argument("--snapshot", type=Path, default=settings.faq_snapshot, help="Snapshot output (default: FAQ_SNAPSHOT_PATH)")
    parser.add_argument("--check", action="store_true", help="Validate only; write nothing (snapshot and index untouched)")
    parser.add_argument("--skip-index", action="store_true", help="Update the snapshot but do not build the retrieval index")
    parser.add_argument("--force-reindex", action="store_true", help="Rebuild the retrieval index even if it is up to date")
    args = parser.parse_args(argv)

    report = run_ingestion(args.source, args.snapshot, dry_run=args.check)
    _print_report(report)
    if not report.ok:
        return 1
    if args.check or args.skip_index:
        return 0
    return 0 if _update_index(settings, force=args.force_reindex) else 1


if __name__ == "__main__":
    sys.exit(main())
