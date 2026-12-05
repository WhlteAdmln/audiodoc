# Copyright (c) 2026 Nikolai Zelensky
"""Extract ODS sheets with lazy row/cell traversal and fixed output limits."""

from collections.abc import Iterator
from itertools import repeat

from odf import teletype
from odf.table import Table

from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    finish_extraction,
    is_budget_spent,
    make_context,
    odf_attribute,
    odf_elements,
)
from audiodoc.document_engine.limits import MAX_SHEET_COLUMNS, MAX_SHEET_ROWS
from audiodoc.document_engine.messages import EXTRACTION_MESSAGES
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


def _row_text(row: object, ctx: ExtractContext) -> str:
    """Join the repeated cells of a row within the column cap up to its last text.

    A covered cell of a merged cell keeps its column as an empty cell. Empty cells
    cost no work per repetition; a non-empty cell past the cap marks the result
    truncated by the column limit.
    """
    cells: list[str] = []
    position = 0
    for cell in _iter_descendants(row, _TABLE_CELL_QNAMES):
        text = _cell_text(cell)
        count = _repeat(cell, "numbercolumnsrepeated")
        if text:
            if position >= MAX_SHEET_COLUMNS:
                ctx.budget.mark_truncated(StopReason.COLUMN_LIMIT)
                break
            cells.extend([""] * (position - len(cells)))
            cells.extend([text] * min(count, MAX_SHEET_COLUMNS - position))
            if position + count > MAX_SHEET_COLUMNS:
                ctx.budget.mark_truncated(StopReason.COLUMN_LIMIT)
                break
        position += count
    return " | ".join(cells)


def _row_lines(table: object, ctx: ExtractContext) -> Iterator[str]:
    """Yield the text of each non-empty repeated row within the row cap.

    Empty rows cost no work per repetition; a non-empty row past the cap marks the
    result truncated by the row limit.
    """
    position = 0
    for row in _iter_descendants(table, _TABLE_ROW_QNAMES):
        ctx.check()
        text = _row_text(row, ctx)
        count = _repeat(row, "numberrowsrepeated")
        if text:
            yield from repeat(text, max(0, min(count, MAX_SHEET_ROWS - position)))
            if position + count > MAX_SHEET_ROWS:
                ctx.budget.mark_truncated(StopReason.ROW_LIMIT)
                return
        position += count


def extract_ods(document: object, *, context: ExtractContext | None = None) -> str:
    """Extract at most the configured number of rows and columns from each sheet."""
    ctx = make_context(context)
    result: list[str] = []

    for table in odf_elements(document, Table):
        ctx.check()
        add_chunk(
            result,
            ctx,
            EXTRACTION_MESSAGES["odf_sheet_label"].format(
                name=odf_attribute(table, "name")
            ),
        )
        if is_budget_spent(ctx):
            break

        for line in _row_lines(table, ctx):
            add_chunk(result, ctx, line)
            if is_budget_spent(ctx):
                break
        if is_budget_spent(ctx):
            break

    return finish_extraction(result, ctx)
