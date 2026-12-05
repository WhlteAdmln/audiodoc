# Copyright (c) 2026 Nikolai Zelensky
"""Extract Excel cell text with row, column, time, and character limits."""

from io import BytesIO

from openpyxl import Workbook, load_workbook

from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    add_rows,
    finish_extraction,
    is_budget_spent,
    make_context,
)
from audiodoc.document_engine.limits import MAX_SHEET_COLUMNS, MAX_SHEET_ROWS
from audiodoc.document_engine.messages import EXTRACTION_MESSAGES
from audiodoc.document_engine.text_budget import StopReason


def _cell_text(value: object) -> str:
    """Return the text of a cell value, empty for a missing value."""
    return "" if value is None else str(value)


def _row_text(row: tuple[object, ...], ctx: ExtractContext) -> str:
    """Join the cells within the column cap up to the last non-empty cell.

    The row holds one cell past the cap; a value there marks the result truncated.
    """
    if any(_cell_text(value) for value in row[MAX_SHEET_COLUMNS:]):
        ctx.budget.mark_truncated(StopReason.COLUMN_LIMIT)
    cells = [_cell_text(value) for value in row[:MAX_SHEET_COLUMNS]]
    while cells and not cells[-1]:
        cells.pop()
    return " | ".join(cells).strip()


def _extract_sheets(workbook: Workbook, ctx: ExtractContext, result: list[str]) -> None:
    """Append the text of every sheet until the budget or deadline ends."""
    for sheet in workbook.worksheets:
        ctx.check()
        add_chunk(
            result,
            ctx,
            EXTRACTION_MESSAGES["xlsx_sheet_label"].format(name=sheet.title),
        )
        if is_budget_spent(ctx):
            break

        # One row and one column past the caps show whether the sheet was cut.
        rows = sheet.iter_rows(
            max_row=MAX_SHEET_ROWS + 1,
            max_col=MAX_SHEET_COLUMNS + 1,
            values_only=True,
        )
        add_rows(
            result,
            ctx,
            rows,
            lambda row: _row_text(row, ctx),
            max_rows=MAX_SHEET_ROWS,
        )
        if is_budget_spent(ctx):
            break


def extract_xlsx(data: bytes, *, context: ExtractContext | None = None) -> str:
    """Extract XLSX cells, bounding even empty or maliciously inflated sheet ranges."""
    ctx = make_context(context)
    workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
    result: list[str] = []

    try:
        _extract_sheets(workbook, ctx, result)
    finally:
        workbook.close()

    return finish_extraction(result, ctx)
