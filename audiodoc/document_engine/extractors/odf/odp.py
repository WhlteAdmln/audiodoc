# Copyright (c) 2026 Nikolai Zelensky
"""Extract OpenDocument Presentation slide text within the shared text budget."""

from itertools import chain

from odf import teletype
from odf.draw import Page
from odf.text import H, P

from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    finish_extraction,
    make_context,
    odf_elements,
)
from audiodoc.errors.messages import EXTRACTION_MESSAGES


def extract_odp(document: object, *, context: ExtractContext | None = None) -> str:
    """Extract ODP text until additional content exceeds the shared budget."""
    ctx = make_context(context)
    result: list[str] = []

    for index, page in enumerate(odf_elements(document, Page)):
        if _extract_page_text(page, index + 1, ctx, result):
            break

    return finish_extraction(result, ctx)


def _extract_page_text(
    page: object,
    slide_number: int,
    ctx: ExtractContext,
    result: list[str],
) -> bool:
    """Add the slide label, then its paragraphs and headings; return truncation."""
    ctx.check()
    if add_chunk(
        result,
        ctx,
        EXTRACTION_MESSAGES["odf_slide_label"].format(index=slide_number),
    ):
        return True

    for paragraph in chain(odf_elements(page, P), odf_elements(page, H)):
        ctx.check()
        if add_chunk(result, ctx, teletype.extractText(paragraph).strip()):
            return True

    return False
