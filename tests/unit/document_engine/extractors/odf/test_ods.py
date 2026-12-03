# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf ods."""

import pytest

import audiodoc.document_engine.extractors.odf.ods as ods_module
from audiodoc.common.deadline import Deadline
from audiodoc.common.text_budget import StopReason, TextBudget
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.document_engine.extractors.odf.ods import extract_ods
from tests.support.builders import create_ods, create_repeated_ods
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


def test_ods_expands_repeated_rows_and_cells() -> None:
    data = create_repeated_ods(
        ((3, (("x", 1), ("1", 1))), (1, (("A", 1), ("z", 2), ("B", 1))))
    )

    text = extract_odf(data, "ods")

    expected_text = "--- Лист: Test sheet ---\nx | 1\nx | 1\nx | 1\nA | z | z | B"
    assert text == expected_text, "repeated rows or cells were not expanded"


def test_ods_keeps_the_position_of_cells_after_a_repeated_gap() -> None:
    data = create_repeated_ods(((1, (("m4", 1), ("", 2), ("k", 1))),))

    text = extract_odf(data, "ods")

    expected_text = "--- Лист: Test sheet ---\nm4 |  |  | k"
    assert text == expected_text, "an empty repeated gap shifted the next cell"


def test_ods_drops_empty_rows_and_trailing_empty_cells() -> None:
    data = create_ods((("a", "b"), ("", ""), ("c", "")))

    text = extract_odf(data, "ods")

    expected_text = "--- Лист: Test sheet ---\na | b\nc"
    assert text == expected_text, "an empty row or trailing cell left a separator"


def test_ods_cuts_a_repeated_row_at_the_row_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ods_module, "MAX_SHEET_ROWS", 2)
    context = ExtractContext(TextBudget(613), Deadline(19))
    data = create_repeated_ods(((3, (("q7", 1),)),))

    text = extract_odf(data, "ods", context=context)

    expected = ("--- Лист: Test sheet ---\nq7\nq7", StopReason.ROW_LIMIT)
    actual = (text, context.budget.stop_reason)
    assert actual == expected, "the row cap was missed"


def test_ods_cuts_a_repeated_cell_at_the_column_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ods_module, "MAX_SHEET_COLUMNS", 2)
    context = ExtractContext(TextBudget(587), Deadline(23))
    data = create_repeated_ods(((1, (("w", 3),)),))

    text = extract_odf(data, "ods", context=context)

    expected = ("--- Лист: Test sheet ---\nw | w", StopReason.COLUMN_LIMIT)
    actual = (text, context.budget.stop_reason)
    assert actual == expected, "the column cap was missed"


def test_ods_ignores_huge_empty_padding_without_truncation() -> None:
    context = ExtractContext(TextBudget(709), Deadline(5))
    data = create_repeated_ods(
        ((1, (("Dauer", 1),)), (2_000_000_000, (("", 2_000_000_000),)))
    )

    text = extract_odf(data, "ods", context=context)

    expected = ("--- Лист: Test sheet ---\nDauer", False)
    actual = (text, context.budget.truncated)
    assert actual == expected, "empty padding was not free"
