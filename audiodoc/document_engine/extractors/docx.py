# Copyright (c) 2026 Nikolai Zelensky
"""Extract paragraphs and table rows from Microsoft Word documents."""

from io import BytesIO

from docx import Document
from docx.document import Document as WordDocument

from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    make_context,
)
from audiodoc.document_engine.limits import MAX_TABLE_ROW_CELLS
from audiodoc.errors.documents import DocumentRejectedError
from audiodoc.errors.messages import ERROR_MESSAGES


class _TableRowTooWideError(DocumentRejectedError):
    """Raised when a DOCX table row spans more grid cells than the limit."""

    public_message = ERROR_MESSAGES["docx_table_row_too_wide"]


def extract_docx(data: bytes, *, context: ExtractContext | None = None) -> str:
    """Extract DOCX paragraphs and table rows while respecting the text budget."""
    ctx = make_context(context)
    document = Document(BytesIO(data))
    _validate_table_row_widths(document, ctx)
    result: list[str] = []

    for paragraph in document.paragraphs:
        ctx.check()
        text = paragraph.text.strip()
        if text:
            add_chunk(result, ctx, text)
        if ctx.budget.truncated:
            return "\n".join(result)

    for table in document.tables:
        for row in table.rows:
            ctx.check()
            cells = [cell.text.strip() for cell in row.cells]
            line = " | ".join(cells)
            if line.strip():
                add_chunk(result, ctx, line)
            if ctx.budget.truncated:
                return "\n".join(result)
    return "\n".join(result)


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
