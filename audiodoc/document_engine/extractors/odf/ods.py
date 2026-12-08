# Copyright (c) 2026 Nikolai Zelensky
"""Extract ODS sheets as tables with lazy row and cell traversal and fixed caps."""

from collections.abc import Iterator
from itertools import repeat

from odf import teletype
from odf.table import Table as SheetElement

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Omission,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.extractors.base import odf_attribute, odf_elements
from audiodoc.document_engine.limits import MAX_SHEET_COLUMNS, MAX_SHEET_ROWS
from audiodoc.document_engine.text_budget import StopReason

_TABLE_NAMESPACE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
_TABLE_ROW_QNAMES = frozenset({(_TABLE_NAMESPACE, "table-row")})
_TABLE_CELL_QNAME = (_TABLE_NAMESPACE, "table-cell")
_TABLE_CELL_QNAMES = frozenset(
    {_TABLE_CELL_QNAME, (_TABLE_NAMESPACE, "covered-table-cell")}
)


def _iter_descendants(
    element: object, qnames: frozenset[tuple[str, str]]
) -> Iterator[object]:
    """Yield matching ODF descendants lazily with an iterator stack."""
    stack = [iter(getattr(element, "childNodes", ()))]
    while stack:
        try:
            node = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        if getattr(node, "qname", None) in qnames:
            yield node
        children = getattr(node, "childNodes", ())
        if children:
            stack.append(iter(children))


def _repeat(element: object, name: str) -> int:
    """Return how many times LibreOffice repeats a row or cell, at least once."""
    return int(str(odf_attribute(element, name) or 1))


def _cell_text(cell: object) -> str:
    """Return the stripped text of a cell, empty for a cell covered by a merge."""
    if getattr(cell, "qname", None) != _TABLE_CELL_QNAME:
        return ""
    return teletype.extractText(cell).strip()


def _row_cells(row: object) -> tuple[tuple[str, ...], bool]:
    """Return the repeated cells of a row within the column cap up to its last text.

    A covered cell of a merged cell keeps its column as an empty cell. Empty cells
    cost no work per repetition. The second value tells whether a cell with text
    past the cap was cut.
    """
    cells: list[str] = []
    position = 0
    for cell in _iter_descendants(row, _TABLE_CELL_QNAMES):
        text = _cell_text(cell)
        count = _repeat(cell, "numbercolumnsrepeated")
        if text:
            if position >= MAX_SHEET_COLUMNS:
                return tuple(cells), True
            cells.extend([""] * (position - len(cells)))
            cells.extend([text] * min(count, MAX_SHEET_COLUMNS - position))
            if position + count > MAX_SHEET_COLUMNS:
                return tuple(cells), True
        position += count
    return tuple(cells), False


def _sheet_blocks(sheet: object, deadline: Deadline) -> Iterator[Block]:
    """Yield the table of the repeated rows with text within the caps, then the cuts.

    Empty rows cost no work per repetition, and the copies of a repeated row share
    one tuple; a row with text past the row cap cuts the sheet.
    """
    rows: list[tuple[str, ...]] = []
    cuts: dict[StopReason, None] = {}
    position = 0
    for row in _iter_descendants(sheet, _TABLE_ROW_QNAMES):
        deadline.check()
        cells, cut = _row_cells(row)
        if cut:
            cuts[StopReason.COLUMN_LIMIT] = None
        count = _repeat(row, "numberrowsrepeated")
        if cells:
            rows.extend(repeat(cells, max(0, min(count, MAX_SHEET_ROWS - position))))
            if position + count > MAX_SHEET_ROWS:
                cuts[StopReason.ROW_LIMIT] = None
                break
        position += count
    if rows:
        yield Table(tuple(rows))
    yield from (Omission(reason) for reason in cuts)


def extract_ods(document: object, deadline: Deadline) -> Iterator[Block]:
    """Yield a section and a table for each sheet within the row and column caps."""
    for sheet in odf_elements(document, SheetElement):
        deadline.check()
        yield Section(SectionKind.SHEET, str(odf_attribute(sheet, "name")))
        yield from _sheet_blocks(sheet, deadline)
