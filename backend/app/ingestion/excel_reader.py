"""Read and validate the FAQ Excel workbook (Pandas + OpenPyXL).

Rules (see PROJECT_SPEC section 4.2):
- Required columns FAQID, Query, Answer, matched exactly after stripping
  leading/trailing whitespace from the header cells. The header is row 1 of the first sheet.
- Query and Answer text is preserved verbatim (never trimmed, translated or rewritten).
  Only FAQID has surrounding whitespace stripped, because it is an identifier.
- Any invalid row makes the whole ingestion fail: no partial knowledge base is produced.
- Fully blank rows are not records; they are skipped and reported as warnings.
"""
import zipfile
from pathlib import Path

import pandas as pd
from openpyxl.utils.exceptions import InvalidFileException

from app.ingestion.models import (
    FAQRecord,
    IngestionResult,
    Issue,
    IssueCode,
    Severity,
)

REQUIRED_COLUMNS = ("FAQID", "Query", "Answer")
SUPPORTED_SUFFIXES = {".xlsx", ".xlsm"}  # formats OpenPyXL can read


def _error(code: IssueCode, message: str, row: int | None = None, column: str | None = None) -> Issue:
    return Issue(severity=Severity.ERROR, code=code, message=message, row=row, column=column)


def _warning(code: IssueCode, message: str, row: int | None = None, column: str | None = None) -> Issue:
    return Issue(severity=Severity.WARNING, code=code, message=message, row=row, column=column)


def _is_empty(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and value != value:  # NaN
        return True
    return isinstance(value, str) and value.strip() == ""


def _to_text(value: object) -> str | None:
    """Convert a cell to text, or None when the cell type is not valid text/number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else str(value)
    return None  # dates, errors and other types are not valid FAQ content


def read_faq_workbook(source: str | Path) -> IngestionResult:
    """Read and validate `source`. Never raises for bad input; problems are returned as issues."""
    path = Path(source)
    result = IngestionResult(source_file=path.name)

    def fail(code: IssueCode, message: str) -> IngestionResult:
        result.issues.append(_error(code, message))
        return result

    if not path.exists():
        return fail(IssueCode.FILE_NOT_FOUND, f"File not found: {path}")
    if not path.is_file():
        return fail(IssueCode.NOT_A_FILE, f"Not a file: {path}")
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        return fail(
            IssueCode.UNSUPPORTED_FORMAT,
            f"Unsupported file type '{path.suffix}'. Use .xlsx (or .xlsm).",
        )

    try:
        with pd.ExcelFile(path, engine="openpyxl") as workbook:
            sheet_names = list(workbook.sheet_names)
            # header=None keeps exact row positions and lets us detect duplicate headers ourselves;
            # keep_default_na=False stops pandas turning answers such as "NA" or "None" into blanks.
            frame = pd.read_excel(
                workbook, sheet_name=0, header=None, dtype=object, keep_default_na=False, na_values=[]
            )
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError) as exc:
        return fail(IssueCode.UNREADABLE_FILE, f"Could not read the Excel file: {type(exc).__name__}: {exc}")

    if len(sheet_names) > 1:
        result.issues.append(
            _warning(
                IssueCode.MULTIPLE_SHEETS,
                f"Only the first sheet '{sheet_names[0]}' is read; ignored sheets: "
                + ", ".join(repr(s) for s in sheet_names[1:]),
            )
        )

    if frame.empty:
        return fail(IssueCode.MISSING_COLUMN, "The first sheet is empty: header row with FAQID, Query, Answer not found.")

    # ---- header (Excel row 1) ----
    header = [("" if _is_empty(v) else str(v).strip()) for v in frame.iloc[0].tolist()]
    column_index: dict[str, int] = {}
    for name in REQUIRED_COLUMNS:
        positions = [i for i, h in enumerate(header) if h == name]
        if not positions:
            result.issues.append(_error(IssueCode.MISSING_COLUMN, f"Required column '{name}' is missing.", row=1, column=name))
        elif len(positions) > 1:
            result.issues.append(_error(IssueCode.DUPLICATE_COLUMN, f"Column '{name}' appears more than once.", row=1, column=name))
        else:
            column_index[name] = positions[0]
    if result.errors:
        return result

    required_positions = set(column_index.values())
    extra_positions = [i for i in range(len(header)) if i not in required_positions]
    data = frame.iloc[1:]
    result.data_rows_read = len(data)

    extra_with_content = [
        header[i] or f"(unnamed column {i + 1})"
        for i in extra_positions
        if any(not _is_empty(v) for v in data.iloc[:, i].tolist())
    ]
    if extra_with_content:
        result.issues.append(
            _warning(IssueCode.EXTRA_COLUMNS, "Columns other than FAQID, Query, Answer are ignored: " + ", ".join(extra_with_content))
        )

    # ---- rows ----
    candidates: list[FAQRecord] = []
    row_of_id: dict[str, list[int]] = {}
    for position, values in zip(data.index.tolist(), data.values.tolist()):
        excel_row = int(position) + 1  # DataFrame index 0 is Excel row 1
        if all(_is_empty(v) for v in values):
            result.blank_rows_skipped += 1
            result.issues.append(_warning(IssueCode.BLANK_ROW, "Blank row skipped.", row=excel_row))
            continue

        parsed: dict[str, str] = {}
        row_ok = True
        empty_codes = {"FAQID": IssueCode.EMPTY_FAQID, "Query": IssueCode.EMPTY_QUERY, "Answer": IssueCode.EMPTY_ANSWER}
        for name in REQUIRED_COLUMNS:
            raw = values[column_index[name]]
            if _is_empty(raw):
                result.issues.append(_error(empty_codes[name], f"{name} is empty.", row=excel_row, column=name))
                row_ok = False
                continue
            text = _to_text(raw)
            if text is None:
                result.issues.append(
                    _error(IssueCode.INVALID_VALUE_TYPE, f"{name} has an unsupported cell type ({type(raw).__name__}); expected text.", row=excel_row, column=name)
                )
                row_ok = False
                continue
            parsed[name] = text.strip() if name == "FAQID" else text

        if not row_ok:
            # Still track an ID that was readable so duplicate detection stays complete.
            if "FAQID" in parsed:
                row_of_id.setdefault(parsed["FAQID"], []).append(excel_row)
            continue
        row_of_id.setdefault(parsed["FAQID"], []).append(excel_row)
        candidates.append(FAQRecord(faq_id=parsed["FAQID"], query=parsed["Query"], answer=parsed["Answer"]))

    for faq_id, rows in row_of_id.items():
        if len(rows) > 1:
            for r in rows:
                others = ", ".join(str(x) for x in rows if x != r)
                result.issues.append(
                    _error(IssueCode.DUPLICATE_FAQID, f"Duplicate FAQID '{faq_id}' (also on row {others}).", row=r, column="FAQID")
                )

    if not result.errors and not candidates:
        result.issues.append(_error(IssueCode.NO_RECORDS, "The file contains no FAQ records."))

    result.issues.sort(key=lambda i: (i.row is None, i.row or 0))
    if result.ok:
        result.records = candidates
    return result
