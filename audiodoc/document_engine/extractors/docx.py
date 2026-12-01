# Copyright (c) 2026 Nikolai Zelensky
"""Extract paragraphs and table rows from Microsoft Word documents."""

from io import BytesIO
from typing import TypeAlias

from docx import Document
from docx.document import Document as WordDocument
from docx.oxml.simpletypes import ST_Merge
from docx.oxml.table import CT_Row, CT_Tc

from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    make_context,
)
from audiodoc.document_engine.limits import MAX_TABLE_ROW_CELLS
from audiodoc.errors.documents import DocumentRejectedError
from audiodoc.errors.messages import ERROR_MESSAGES

_RowStarts: TypeAlias = dict[int, tuple[str, int]]


class _TableRowTooWideError(DocumentRejectedError):
    """Raised when a DOCX table row spans more grid cells than the limit."""

    public_message = ERROR_MESSAGES["docx_table_row_too_wide"]


def extract_docx(data: bytes, *, context: ExtractContext | None = None) -> str:
    """Extract DOCX paragraphs and table rows while respecting the text budget."""
    ctx = make_context(context)
    document = Document(BytesIO(data))
    _validate_table_row_widths(document, ctx)
    result: list[str] = []

    if not _extract_paragraphs(document, ctx, result):
        _extract_table_rows(document, ctx, result)
    return "\n".join(result)


def _extract_paragraphs(
    document: WordDocument, ctx: ExtractContext, result: list[str]
) -> bool:
    """Add the non-empty paragraphs and return whether the budget is truncated."""
    for paragraph in document.paragraphs:
        ctx.check()
        text = paragraph.text.strip()
        if text:
            add_chunk(result, ctx, text)
        if ctx.budget.truncated:
            return True
    return False


def _extract_table_rows(
    document: WordDocument, ctx: ExtractContext, result: list[str]
) -> None:
    """Add the non-blank table rows until the budget is truncated."""
    for table in document.element.body.tbl_lst:
        row_above: _RowStarts = {}
        for row in table.tr_lst:
            ctx.check()
            cells, row_above = _row_cells(row, row_above)
            line = " | ".join(cells)
            if line.strip():
                add_chunk(result, ctx, line)
            if ctx.budget.truncated:
                return


def _row_cells(row: CT_Row, row_above: _RowStarts) -> tuple[list[str], _RowStarts]:
    """Return the stripped cell texts of a row the way python-docx `row.cells` does.

    A cell spanning several grid columns repeats once per column. A vertical merge
    continuation repeats the cell that starts at its grid offset in the row above;
    `row_above` holds those cells already resolved, so a row costs work linear in
    its cells instead of walking up the table. The second value maps each grid
    offset where a cell of this row starts to its resolved text and span.
    """
    cells: list[str] = []
    starts: _RowStarts = {}
    offset = row.grid_before
    for tc in row.tc_lst:
        if tc.vMerge == ST_Merge.CONTINUE:
            if offset not in row_above:
                message = f"no cell above the merged cell at grid offset {offset}"
                raise ValueError(message)
            cell = row_above[offset]
        else:
            cell = (_cell_text(tc), tc.grid_span)
        starts[offset] = cell
        text, span = cell
        cells.extend([text] * span)
        offset += tc.grid_span
    return cells, starts


def _cell_text(tc: CT_Tc) -> str:
    """Return the stripped text of a cell, its paragraphs joined by line breaks."""
    return "\n".join(paragraph.text for paragraph in tc.p_lst).strip()


def _validate_table_row_widths(document: WordDocument, ctx: ExtractContext) -> None:
    """Reject rows whose cells span more grid columns than the limit.

    python-docx yields a spanned cell once per grid column it spans, so the
    span sum bounds the size of `row.cells`.
    """
    for row in document.element.xpath(".//w:tr"):
        ctx.check()
        width = sum(cell.grid_span for cell in row.tc_lst)
        if width > MAX_TABLE_ROW_CELLS:
            raise _TableRowTooWideError
