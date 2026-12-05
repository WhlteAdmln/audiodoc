# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the shared extractor helpers."""

from hypothesis import given
from hypothesis import strategies as st

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    add_rows,
)
from audiodoc.document_engine.text_budget import StopReason, TextBudget


@given(
    rows=st.lists(st.text(max_size=12), max_size=40),
    max_rows=st.integers(min_value=1, max_value=30),
)
def test_add_rows_never_adds_more_than_max_rows(rows: list[str], max_rows: int) -> None:
    budget_limit = 9_973
    deadline_seconds = 47
    context = ExtractContext(TextBudget(budget_limit), Deadline(deadline_seconds))
    chunks: list[str] = []

    add_rows(chunks, context, rows, str, max_rows=max_rows)

    assert len(chunks) <= max_rows, "more rows were added than the row cap allows"


def test_add_rows_records_the_row_limit_for_a_row_past_the_cap() -> None:
    context = ExtractContext(TextBudget(311), Deadline(23))
    rows = ["Ряд 1", "row two", "третий"]

    add_rows([], context, rows, str, max_rows=2)

    assert context.budget.stop_reason is StopReason.ROW_LIMIT, "row cut not recorded"


def test_add_rows_stops_when_the_budget_is_spent() -> None:
    context = ExtractContext(TextBudget(4), Deadline(29))
    chunks: list[str] = []

    add_rows(chunks, context, ["Zeile-1", "ряд 2"], str, max_rows=5)

    expected_chunks = ["Zeil"]
    assert chunks == expected_chunks, "rows were added after the budget was spent"


def test_add_rows_keeps_a_sheet_that_ends_at_the_cap_complete() -> None:
    context = ExtractContext(TextBudget(127), Deadline(19))
    rows = ["ä;ß", "  gamma  "]

    add_rows([], context, rows, str, max_rows=2)

    assert context.budget.truncated is False, "a sheet within the cap was truncated"


def test_add_chunk_reports_a_budget_cut_by_the_chunk() -> None:
    context = ExtractContext(TextBudget(6), Deadline(31))

    truncated = add_chunk([], context, "Abschnitt-9")

    assert truncated is True, "a cut chunk did not report the truncation"


def test_add_chunk_reports_no_cut_for_a_chunk_that_fits() -> None:
    context = ExtractContext(TextBudget(40), Deadline(17))

    truncated = add_chunk([], context, "глава 3")

    assert truncated is False, "a fitting chunk reported a truncation"
