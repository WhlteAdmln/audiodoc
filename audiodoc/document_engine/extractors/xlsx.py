# Copyright (c) 2026 Nikolai Zelensky
"""Extract Excel sheets as tables within row and column caps."""

from collections.abc import Generator, Iterable, Iterator
from io import BytesIO

from openpyxl import Workbook, load_workbook

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Omission,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.limits import MAX_SHEET_COLUMNS, MAX_SHEET_ROWS
from audiodoc.document_engine.text_budget import StopReason


def extract_xlsx(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield a section and a table for each sheet, bounding inflated sheet ranges.

    One row and one column past the caps show whether a sheet was cut.
    """
    workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
    try:
        yield from _workbook_blocks(workbook, context.deadline)
    finally:
        workbook.close()


def _workbook_blocks(workbook: Workbook, deadline: Deadline) -> Iterator[Block]:
    """Yield the section and the blocks of each sheet of an open workbook."""
    for sheet in workbook.worksheets:
        deadline.check()
        yield Section(SectionKind.SHEET, sheet.title)
        yield from _sheet_blocks(
            sheet.iter_rows(
                max_row=MAX_SHEET_ROWS + 1,
                max_col=MAX_SHEET_COLUMNS + 1,
                values_only=True,
            ),
            deadline,
        )


def _sheet_blocks(
    rows: Iterable[tuple[object, ...]], deadline: Deadline
) -> Iterator[Block]:
    """Yield the table of the rows with text within the caps, then the caps that cut it.

    A row after the row cap, even an empty one, and a cell with text after the
    column cap cut the sheet.
    """
    table: list[tuple[str, ...]] = []
    cuts: dict[StopReason, None] = {}
    for number, row in enumerate(rows, start=1):
        if number > MAX_SHEET_ROWS:
            cuts[StopReason.ROW_LIMIT] = None
            break
        deadline.check()
        if any(_cell_text(value) for value in row[MAX_SHEET_COLUMNS:]):
            cuts[StopReason.COLUMN_LIMIT] = None
        if cells := _cells(row[:MAX_SHEET_COLUMNS]):
            table.append(cells)
    if table:
        yield Table(tuple(table))
    yield from (Omission(reason) for reason in cuts)


def _cells(row: tuple[object, ...]) -> tuple[str, ...]:
    """Return the stripped cell texts of a row up to its last cell with text."""
    cells = [_cell_text(value) for value in row]
    while cells and not cells[-1]:
        cells.pop()
    return tuple(cells)


def _cell_text(value: object) -> str:
    """Return the stripped text of a cell value, empty for a missing value."""
    return "" if value is None else str(value).strip()
