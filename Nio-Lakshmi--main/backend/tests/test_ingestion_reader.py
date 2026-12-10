from datetime import datetime

from app.ingestion import IssueCode, read_faq_workbook


def codes(result, severity=None):
    return [i.code for i in result.issues if severity is None or i.severity.value == severity]


def test_valid_file(make_xlsx, good_rows):
    result = read_faq_workbook(make_xlsx(good_rows))
    assert result.ok and result.issues == []
    assert [r.faq_id for r in result.records] == ["T001", "T002", "T003"]
    assert result.data_rows_read == 3


def test_original_text_preserved_exactly(make_xlsx):
    tricky = [
        ["T1", "Q1?", "  padded answer with trailing space  "],
        ["T2", "Q2?", "line one\nline two"],
        ["T3", "Q3?", "NA"],
        ["T4", "Q4?", "None"],
        ["T5", "Q5?", "Yes."],
        ["T6", "మీ దగ్గర ఏ ఏ ప్రొడక్ట్స్ ఉన్నాయి?", "आपके पास ₹1,50,000 तक 12.5% – “quoted”"],
        ["T7", "Q7?", "x" * 5000],
    ]
    result = read_faq_workbook(make_xlsx(tricky))
    assert result.ok
    assert [r.answer for r in result.records] == [row[2] for row in tricky]
    assert [r.query for r in result.records] == [row[1] for row in tricky]


def test_column_names_with_whitespace_are_accepted(make_xlsx, good_rows):
    result = read_faq_workbook(make_xlsx(good_rows, header=[" FAQID ", "Query\t", "  Answer"]))
    assert result.ok and len(result.records) == 3


def test_columns_in_different_order(make_xlsx):
    path = make_xlsx([["Syn answer", "T1", "Syn q?"]], header=["Answer", "FAQID", "Query"])
    result = read_faq_workbook(path)
    assert result.ok
    assert result.records[0].faq_id == "T1" and result.records[0].answer == "Syn answer"


def test_faqid_whitespace_stripped_but_query_answer_not(make_xlsx):
    result = read_faq_workbook(make_xlsx([["  T1  ", " q ", " a "]]))
    r = result.records[0]
    assert (r.faq_id, r.query, r.answer) == ("T1", " q ", " a ")


def test_numeric_faqid_preserved_as_text(make_xlsx):
    result = read_faq_workbook(make_xlsx([[101, "q?", "a"], [102.0, "q2?", "a2"]]))
    assert [r.faq_id for r in result.records] == ["101", "102"]


def test_missing_each_required_column(make_xlsx):
    for missing in ("FAQID", "Query", "Answer"):
        header = [c for c in ("FAQID", "Query", "Answer") if c != missing]
        result = read_faq_workbook(make_xlsx([["a", "b"]], header=header))
        assert not result.ok
        assert codes(result) == [IssueCode.MISSING_COLUMN]
        assert result.issues[0].column == missing
        assert result.records == []


def test_column_names_are_case_sensitive_so_wrong_case_is_reported(make_xlsx):
    result = read_faq_workbook(make_xlsx([["T1", "q", "a"]], header=["faqid", "Query", "Answer"]))
    assert codes(result) == [IssueCode.MISSING_COLUMN]


def test_duplicate_column(make_xlsx):
    result = read_faq_workbook(make_xlsx([["T1", "q", "a", "b"]], header=["FAQID", "Query", "Answer", "Answer"]))
    assert codes(result) == [IssueCode.DUPLICATE_COLUMN]


def test_empty_fields_report_exact_rows_and_all_are_listed(make_xlsx):
    rows = [
        ["T1", "q?", "a"],
        [None, "q2?", "a2"],        # row 3: empty FAQID
        ["T3", None, "a3"],         # row 4: empty Query
        ["T4", "q4?", None],        # row 5: empty Answer
        ["T5", "q5?", "   "],       # row 6: whitespace-only Answer counts as empty
    ]
    result = read_faq_workbook(make_xlsx(rows))
    assert not result.ok and result.records == []
    found = [(i.row, i.code) for i in result.errors]
    assert found == [
        (3, IssueCode.EMPTY_FAQID),
        (4, IssueCode.EMPTY_QUERY),
        (5, IssueCode.EMPTY_ANSWER),
        (6, IssueCode.EMPTY_ANSWER),
    ]


def test_duplicate_faqids_flag_every_involved_row(make_xlsx):
    rows = [["T1", "a?", "x"], ["T2", "b?", "y"], ["T1", "c?", "z"], ["  T1 ", "d?", "w"]]
    result = read_faq_workbook(make_xlsx(rows))
    dup = [(i.row) for i in result.errors if i.code is IssueCode.DUPLICATE_FAQID]
    assert dup == [2, 4, 5]
    assert result.records == []


def test_duplicate_detection_is_exact_case_sensitive(make_xlsx):
    result = read_faq_workbook(make_xlsx([["T1", "a?", "x"], ["t1", "b?", "y"]]))
    assert result.ok


def test_blank_rows_are_skipped_and_reported_not_silent(make_xlsx):
    rows = [["T1", "q?", "a"], [None, None, None], ["T2", "q2?", "a2"]]
    result = read_faq_workbook(make_xlsx(rows))
    assert result.ok and len(result.records) == 2
    assert result.blank_rows_skipped == 1
    blank = [i for i in result.warnings if i.code is IssueCode.BLANK_ROW]
    assert [i.row for i in blank] == [3]


def test_header_must_be_row_one(make_xlsx):
    path = make_xlsx([["FAQID", "Query", "Answer"], ["T1", "q?", "a"]], header=[None, None, None])
    result = read_faq_workbook(path)
    assert not result.ok and codes(result)[0] is IssueCode.MISSING_COLUMN


def test_extra_columns_warn_but_do_not_fail(make_xlsx):
    rows = [["T1", "q?", "a", "internal note"]]
    result = read_faq_workbook(make_xlsx(rows, header=["FAQID", "Query", "Answer", "Notes"]))
    assert result.ok
    assert codes(result, "warning") == [IssueCode.EXTRA_COLUMNS]
    assert "Notes" in result.warnings[0].message


def test_only_first_sheet_read_with_warning(make_xlsx, good_rows):
    result = read_faq_workbook(make_xlsx(good_rows, extra_sheets=["Archive"]))
    assert result.ok and len(result.records) == 3
    assert codes(result, "warning") == [IssueCode.MULTIPLE_SHEETS]


def test_header_only_file_has_no_records(make_xlsx):
    result = read_faq_workbook(make_xlsx([]))
    assert codes(result) == [IssueCode.NO_RECORDS]


def test_completely_empty_sheet(make_xlsx):
    result = read_faq_workbook(make_xlsx([], header=None))
    assert not result.ok and codes(result)[0] is IssueCode.MISSING_COLUMN


def test_invalid_cell_types(make_xlsx):
    rows = [["T1", "q?", datetime(2026, 1, 1)], ["T2", "q?", True]]
    result = read_faq_workbook(make_xlsx(rows))
    assert [(i.row, i.code) for i in result.errors] == [(2, IssueCode.INVALID_VALUE_TYPE), (3, IssueCode.INVALID_VALUE_TYPE)]


def test_file_not_found(tmp_path):
    result = read_faq_workbook(tmp_path / "missing.xlsx")
    assert codes(result) == [IssueCode.FILE_NOT_FOUND]


def test_directory_is_not_a_file(tmp_path):
    assert codes(read_faq_workbook(tmp_path)) == [IssueCode.NOT_A_FILE]


def test_text_file_renamed_to_xlsx_is_unreadable(tmp_path):
    bad = tmp_path / "fake.xlsx"
    bad.write_text("this is not an Excel file")
    assert codes(read_faq_workbook(bad)) == [IssueCode.UNREADABLE_FILE]


def test_zero_byte_file_is_unreadable(tmp_path):
    empty = tmp_path / "empty.xlsx"
    empty.write_bytes(b"")
    assert codes(read_faq_workbook(empty)) == [IssueCode.UNREADABLE_FILE]


def test_truncated_xlsx_is_unreadable(make_xlsx, good_rows, tmp_path):
    path = make_xlsx(good_rows)
    cut = tmp_path / "cut.xlsx"
    cut.write_bytes(path.read_bytes()[:200])
    assert codes(read_faq_workbook(cut)) == [IssueCode.UNREADABLE_FILE]


def test_unsupported_extensions(tmp_path):
    for name in ("faq.xls", "faq.csv", "faq.txt", "faq"):
        f = tmp_path / name
        f.write_text("x")
        assert codes(read_faq_workbook(f)) == [IssueCode.UNSUPPORTED_FORMAT], name
