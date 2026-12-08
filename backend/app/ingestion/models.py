"""Data models for FAQ ingestion results."""
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Severity(str, Enum):
    ERROR = "error"      # makes the whole ingestion fail
    WARNING = "warning"  # reported, does not fail the ingestion


class IssueCode(str, Enum):
    FILE_NOT_FOUND = "file_not_found"
    NOT_A_FILE = "not_a_file"
    UNSUPPORTED_FORMAT = "unsupported_format"
    UNREADABLE_FILE = "unreadable_file"
    MISSING_COLUMN = "missing_column"
    DUPLICATE_COLUMN = "duplicate_column"
    EMPTY_FAQID = "empty_faqid"
    EMPTY_QUERY = "empty_query"
    EMPTY_ANSWER = "empty_answer"
    INVALID_VALUE_TYPE = "invalid_value_type"
    DUPLICATE_FAQID = "duplicate_faqid"
    NO_RECORDS = "no_records"
    EXTRA_COLUMNS = "extra_columns"
    BLANK_ROW = "blank_row"
    MULTIPLE_SHEETS = "multiple_sheets"


class Issue(BaseModel):
    model_config = ConfigDict(frozen=True)

    severity: Severity
    code: IssueCode
    message: str
    row: int | None = Field(default=None, description="Excel row number (header is row 1)")
    column: str | None = None


class FAQRecord(BaseModel):
    """One validated FAQ entry. query/answer are stored exactly as in the Excel file."""

    model_config = ConfigDict(frozen=True)

    faq_id: str
    query: str
    answer: str


class IngestionResult(BaseModel):
    """Outcome of reading and validating one Excel file.

    `records` is populated only when there are no errors, so a partially valid
    file can never be mistaken for a usable knowledge base.
    """

    source_file: str
    records: list[FAQRecord] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)
    data_rows_read: int = 0
    blank_rows_skipped: int = 0

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity is Severity.ERROR]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity is Severity.WARNING]

    @property
    def ok(self) -> bool:
        return not self.errors
