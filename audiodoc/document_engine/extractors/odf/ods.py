# Copyright (c) 2026 Nikolai Zelensky
"""Extract ODS sheets with lazy row/cell traversal and fixed output limits."""

from collections.abc import Iterator

from odf import teletype
from odf.table import Table

from audiodoc.common.text_budget import StopReason
from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    add_rows,
    finish_extraction,
    is_budget_spent,
    make_context,
    odf_attribute,
    odf_elements,
)
from audiodoc.document_engine.limits import MAX_SHEET_COLUMNS, MAX_SHEET_ROWS
from audiodoc.errors.messages import EXTRACTION_MESSAGES

_TABLE_ROW_QNAME = ("urn:oasis:names:tc:opendocument:xmlns:table:1.0", "table-row")
_TABLE_CELL_QNAME = ("urn:oasis:names:tc:opendocument:xmlns:table:1.0", "table-cell")


def _iter_descendants(element: object, qname: tuple[str, str]) -> Iterator[object]:
    """Yield matching ODF descendants lazily with an iterator stack."""
    stack = [iter(getattr(element, "childNodes", ()))]
    while stack:
        try:
            node = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        if getattr(node, "qname", None) == qname:
            yield node
        children = getattr(node, "childNodes", ())
        if children:
            stack.append(iter(children))


def _row_text(row: object, ctx: ExtractContext) -> str:
    """Join the text of at most the configured number of cells in a row.

    A non-empty cell past the cap marks the result truncated by the column limit.
    """
    cells = _iter_descendants(row, _TABLE_CELL_QNAME)
    cell_text = []
    for index, cell in enumerate(cells):
        text = teletype.extractText(cell).strip()
        if index < MAX_SHEET_COLUMNS:
            cell_text.append(text)
        elif text:
            ctx.budget.mark_truncated(StopReason.COLUMN_LIMIT)
            break
    return " | ".join(cell_text)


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

        add_rows(
            result,
            ctx,
            _iter_descendants(table, _TABLE_ROW_QNAME),
            lambda row: _row_text(row, ctx),
            max_rows=MAX_SHEET_ROWS,
        )
        if is_budget_spent(ctx):
            break

    return finish_extraction(result, ctx)
