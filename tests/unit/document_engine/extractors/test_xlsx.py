# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors xlsx."""

from pathlib import Path

import pytest
from defusedxml.common import EntitiesForbidden

import audiodoc.document_engine.extractors.xlsx as xlsx_module
from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.xlsx import extract_xlsx
from audiodoc.document_engine.text_budget import StopReason, TextBudget
from tests.support.document_engine.builders import create_xlsx
from tests.support.document_engine.hostile_documents import with_external_entity
from tests.support.document_engine.openpyxl_workbooks import FakeSheet, FakeWorkbook


@pytest.fixture(name="capped_workbook")
def fixture_capped_workbook(monkeypatch: pytest.MonkeyPatch) -> FakeWorkbook:
    """Serve a three-row workbook to the extractor with two-row and column caps."""
    sheet = FakeSheet(
        "Capped", [("one", "two"), ("three", "four"), ("must not be read",)]
    )
    workbook = FakeWorkbook([sheet])
    monkeypatch.setattr(xlsx_module, "MAX_SHEET_ROWS", 2)
    monkeypatch.setattr(xlsx_module, "MAX_SHEET_COLUMNS", 2)
    monkeypatch.setattr(
        xlsx_module, "load_workbook", lambda *_args, **_kwargs: workbook
    )
    return workbook


def test_xlsx_reads_one_row_and_column_past_the_caps(
    capped_workbook: FakeWorkbook,
) -> None:
    extract_xlsx(b"workbook", context=ExtractContext(TextBudget(100), Deadline(10)))

    sheet = capped_workbook.worksheets[0]
    expected_arguments = {
        "max_row": 3,
        "max_col": 3,
        "values_only": True,
        "closed": True,
    }
    actual_arguments = {**sheet.read_arguments, "closed": capped_workbook.closed}
    assert actual_arguments == expected_arguments, (
        "one row and column past the caps must be read and the workbook closed"
    )


@pytest.mark.usefixtures("capped_workbook")
@pytest.mark.parametrize(
    ("row", "expected_count"),
    [("one | two", 1), ("three | four", 1), ("must not be read", 0)],
)
def test_xlsx_extracts_only_rows_within_caps(row: str, expected_count: int) -> None:
    text = extract_xlsx(
        b"workbook", context=ExtractContext(TextBudget(100), Deadline(10))
    )

    assert text.count(row) == expected_count, (
        "only rows within the caps must be extracted"
    )


@pytest.mark.usefixtures("capped_workbook")
def test_xlsx_records_the_row_limit_for_a_row_past_the_cap() -> None:
    context = ExtractContext(TextBudget(100), Deadline(10))

    extract_xlsx(b"workbook", context=context)

    assert context.budget.stop_reason is StopReason.ROW_LIMIT, "row cut not recorded"


@pytest.fixture(name="wide_workbook")
def fixture_wide_workbook(monkeypatch: pytest.MonkeyPatch) -> FakeWorkbook:
    """Serve a sheet with a cell past a two-column cap and a second sheet."""
    wide = FakeSheet("Wide", [("Kd", 41, "past the cap")])
    second = FakeSheet("Zweites", [("Ω-3",)])
    workbook = FakeWorkbook([wide, second])
    monkeypatch.setattr(xlsx_module, "MAX_SHEET_COLUMNS", 2)
    monkeypatch.setattr(
        xlsx_module, "load_workbook", lambda *_args, **_kwargs: workbook
    )
    return workbook


@pytest.mark.usefixtures("wide_workbook")
def test_xlsx_records_the_column_limit_for_a_cell_past_the_cap() -> None:
    context = ExtractContext(TextBudget(100), Deadline(10))

    extract_xlsx(b"workbook", context=context)

    assert context.budget.stop_reason is StopReason.COLUMN_LIMIT, "column cut missed"


@pytest.mark.usefixtures("wide_workbook")
def test_xlsx_reads_the_next_sheet_after_a_cut_sheet() -> None:
    text = extract_xlsx(
        b"workbook", context=ExtractContext(TextBudget(100), Deadline(10))
    )

    expected_text = "--- Лист: Wide ---\nKd | 41\n--- Лист: Zweites ---\nΩ-3"
    assert text == expected_text, "a cut sheet stopped the extraction"


@pytest.mark.usefixtures("wide_workbook")
def test_xlsx_stops_before_the_next_sheet_when_the_budget_is_spent() -> None:
    text = extract_xlsx(
        b"workbook", context=ExtractContext(TextBudget(22), Deadline(10))
    )

    expected_text = "--- Лист: Wide ---\nKd "
    assert text == expected_text, "text past the budget was extracted"


@pytest.fixture(name="gapped_workbook")
def fixture_gapped_workbook(monkeypatch: pytest.MonkeyPatch) -> FakeWorkbook:
    """Serve a sheet whose row has an inner and trailing empty cells."""
    sheet = FakeSheet("Gaps", [("Kp", None, 7, "", None, None)])
    workbook = FakeWorkbook([sheet])
    monkeypatch.setattr(
        xlsx_module, "load_workbook", lambda *_args, **_kwargs: workbook
    )
    return workbook


@pytest.mark.usefixtures("gapped_workbook")
def test_xlsx_ends_row_at_last_non_empty_cell() -> None:
    text = extract_xlsx(
        b"workbook", context=ExtractContext(TextBudget(100), Deadline(10))
    )

    expected_text = "--- Лист: Gaps ---\nKp |  | 7"
    assert text == expected_text, "a row must keep inner gaps and end at its last cell"


def test_xlsx_extracts_workbook_rows_without_padding() -> None:
    text = extract_xlsx(create_xlsx())

    expected_text = "--- Лист: Test sheet ---\nName | Value\nDocument engine | Works!"
    assert text == expected_text, "rows of a real workbook must not be padded"


def test_xlsx_extracts_text_as_string() -> None:
    text = extract_xlsx(create_xlsx())

    assert isinstance(text, str), "the extractor must return text"


@pytest.mark.parametrize(
    "expected_fragment",
    ["--- Лист: Test sheet ---", "Name | Value", "Document engine | Works!"],
)
def test_xlsx_extracts_sheet_name_and_rows(expected_fragment: str) -> None:
    text = extract_xlsx(create_xlsx())

    assert expected_fragment in text, "the sheet header and rows must be extracted"


def test_xlsx_rejects_a_worksheet_with_an_external_entity(tmp_path: Path) -> None:
    secret = tmp_path / "ledger.csv"
    secret.write_text("IBAN DE44 5001", encoding="utf-8")
    data = with_external_entity(
        create_xlsx(), "xl/worksheets/sheet1.xml", "Document engine", secret
    )

    with pytest.raises(ValueError, match="Unable to read workbook") as caught:
        extract_xlsx(data)

    assert isinstance(caught.value.__cause__, EntitiesForbidden), (
        "the worksheet entity was not refused by defusedxml"
    )
