#!/usr/bin/env python3
"""Validate the FAQ Excel file and update the validated FAQ snapshot.

Usage (from the project root, using the backend virtual environment):
    backend/.venv/bin/python scripts/ingest_faq.py            # ingest
    backend/.venv/bin/python scripts/ingest_faq.py --check    # validate only, write nothing
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.ingestion.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
