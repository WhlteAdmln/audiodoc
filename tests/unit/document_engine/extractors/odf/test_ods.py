# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf ods."""

import pytest

import audiodoc.document_engine.extractors.odf.ods as ods_module
from audiodoc.common.deadline import Deadline
from audiodoc.common.text_budget import StopReason, TextBudget
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.document_engine.extractors.odf.ods import extract_ods
from tests.support.builders import create_ods
from tests.support.odf_documents import load_document


def test_ods_stops_at_configured_row_and_column_caps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ods_module, "MAX_SHEET_ROWS", 1)
    monkeypatch.setattr(ods_module, "MAX_SHEET_COLUMNS", 1)
    text = extract_odf(create_ods(), "ods")
    expected_text = "--- Лист: Test sheet ---\nName"
    assert text == expected_text, "the row and column caps were not applied"


@pytest.mark.parametrize(
    ("cap_name", "expected_reason"),
    [
        ("MAX_SHEET_ROWS", StopReason.ROW_LIMIT),
        ("MAX_SHEET_COLUMNS", StopReason.COLUMN_LIMIT),
    ],
)
def test_ods_records_the_limit_that_cut_the_sheet(
    monkeypatch: pytest.MonkeyPatch, cap_name: str, expected_reason: StopReason
) -> None:
    monkeypatch.setattr(ods_module, cap_name, 1)
    context = ExtractContext(TextBudget(523), Deadline(17))

    extract_odf(create_ods(), "ods", context=context)

    assert context.budget.stop_reason is expected_reason, "the sheet cut was missed"


@pytest.mark.parametrize(
    ("row", "expected_truncated"),
    [(("Kód", "", "x9"), True), (("Kód", ""), False)],
)
def test_ods_marks_only_text_past_the_column_cap(
    monkeypatch: pytest.MonkeyPatch,
    row: tuple[str, ...],
    *,
    expected_truncated: bool,
) -> None:
    monkeypatch.setattr(ods_module, "MAX_SHEET_COLUMNS", 1)
    context = ExtractContext(TextBudget(401), Deadline(13))

    extract_odf(create_ods((row,)), "ods", context=context)

    assert context.budget.truncated is expected_truncated, "wrong column cut flag"


def test_ods_stops_at_the_text_budget() -> None:
    context = ExtractContext(TextBudget(29), Deadline(11))

    text = extract_odf(create_ods(), "ods", context=context)

    expected_text = "--- Лист: Test sheet ---\nName"
    assert text == expected_text, "text past the budget was extracted"


def test_ods_extracts_sheet_names_and_rows() -> None:
    data = create_ods()
    text = extract_odf(data, "ods")

    expected_text = "--- Лист: Test sheet ---\nName | Value\nDocument engine | Works!"
    assert text == expected_text, "wrong sheet text from the ODF dispatcher"


def test_ods_extracts_sheet_names_and_rows_from_loaded_document() -> None:
    data = create_ods()

    text = extract_ods(load_document(data))

    expected_text = "--- Лист: Test sheet ---\nName | Value\nDocument engine | Works!"
    assert text == expected_text, "wrong sheet text from a loaded document"
