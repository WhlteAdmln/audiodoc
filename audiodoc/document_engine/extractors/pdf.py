# Copyright (c) 2026 Nikolai Zelensky
"""Extract the text of each PDF page, recognizing pages without a text layer."""

import logging
import math
from collections.abc import Generator

import pymupdf

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph, Section, SectionKind
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.limits import (
    MAX_DOCUMENT_PAGES,
    MAX_IMAGE_PIXELS,
    PDF_OCR_DPI,
    PDF_OCR_MIN_DPI,
)
from audiodoc.document_engine.messages import ERROR_MESSAGES
from audiodoc.document_engine.ocr import extract_image_text

logger = logging.getLogger(__name__)


class _InvalidPdfPageSizeError(DocumentRejectedError):
    """Raised when a PDF page has invalid dimensions."""

    public_message = ERROR_MESSAGES["invalid_pdf_page_size"]


class _PdfPageTooLargeError(DocumentRejectedError):
    """Raised when a PDF page exceeds the safe OCR pixel limit."""

    public_message = ERROR_MESSAGES["pdf_page_too_large"]


class _PdfTooManyPagesError(DocumentRejectedError):
    """Raised when a PDF document exceeds the page limit."""

    public_message = ERROR_MESSAGES["pdf_too_many_pages"]


def _render_dpi(page: pymupdf.Page) -> int:
    """Choose the highest OCR DPI whose rendered page stays under the pixel cap."""
    page_rect = page.rect
    width_inches = float(page_rect.width) / 72.0
    height_inches = float(page_rect.height) / 72.0
    if (
        not math.isfinite(width_inches)
        or not math.isfinite(height_inches)
        or width_inches <= 0
        or height_inches <= 0
    ):
        raise _InvalidPdfPageSizeError

    dpi = min(
        PDF_OCR_DPI, int(math.sqrt(MAX_IMAGE_PIXELS / (width_inches * height_inches)))
    )
    while dpi >= PDF_OCR_MIN_DPI:
        pixels = math.ceil(width_inches * dpi) * math.ceil(height_inches * dpi)
        if pixels <= MAX_IMAGE_PIXELS:
            return dpi
        dpi -= 1
    raise _PdfPageTooLargeError


def _render_page_png(page: pymupdf.Page) -> bytes:
    """Render a page without alpha at the capped OCR DPI as PNG bytes."""
    pixmap = page.get_pixmap(dpi=_render_dpi(page), alpha=False)
    return pixmap.tobytes("png")


def _has_drawn_content(page: pymupdf.Page) -> bool:
    """Return whether the page draws anything that OCR could read."""
    return bool(page.get_bboxlog())


def _page_text(page: pymupdf.Page, page_number: int, deadline: Deadline) -> str:
    """Return the page's text layer, or its OCR text when it only draws content."""
    deadline.check()
    text = page.get_text("text").strip()
    deadline.check()
    if text or not _has_drawn_content(page):
        return text
    logger.info("PDF page %s has no text layer; starting OCR", page_number)
    deadline.check()
    image_data = _render_page_png(page)
    return extract_image_text(image_data, deadline=deadline).strip()


def extract_pdf(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield the section and text of each page that has text, reading pages lazily.

    A page is read before its section is yielded, so a page without text yields
    nothing, and the next page is read only when the caller asks for more blocks.
    """
    with pymupdf.open(stream=data, filetype="pdf") as document:
        if document.page_count > MAX_DOCUMENT_PAGES:
            raise _PdfTooManyPagesError
        for number, page in enumerate(document, start=1):
            text = _page_text(page, number, context.deadline)
            if text:
                yield Section(SectionKind.PAGE, str(number))
                yield Paragraph(text)
