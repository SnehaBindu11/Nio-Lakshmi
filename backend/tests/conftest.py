"""Shared fixtures. All Excel files here are SYNTHETIC test data, never company knowledge."""
from datetime import datetime
from pathlib import Path
from typing import Callable

import openpyxl
import pytest

HEADER = ["FAQID", "Query", "Answer"]


@pytest.fixture
def make_xlsx(tmp_path: Path) -> Callable[..., Path]:
    def _make(rows: list[list], header: list | None = HEADER, name: str = "faq.xlsx", extra_sheets: list[str] | None = None) -> Path:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Sheet1"
        if header is not None:
            ws.append(header)
        for row in rows:
            ws.append(row)
        for sheet in extra_sheets or []:
            wb.create_sheet(sheet).append(["other"])
        path = tmp_path / name
        wb.save(path)
        return path

    return _make


@pytest.fixture
def good_rows() -> list[list]:
    return [
        ["T001", "Synthetic question one?", "Synthetic answer one."],
        ["T002", "Synthetic question two?", "Synthetic answer two."],
        ["T003", "Synthetic question three?", "Synthetic answer three."],
    ]


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 1, 1)
