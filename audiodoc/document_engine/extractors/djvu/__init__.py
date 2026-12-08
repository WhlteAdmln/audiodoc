# Copyright (c) 2026 Nikolai Zelensky
"""Extract DJVU text page by page, recognizing pages without a text layer."""

import logging
import tempfile
from collections.abc import Generator
from pathlib import Path

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Omission,
    Paragraph,
    Section,
    SectionKind,
)
from audiodoc.document_engine.errors.documents import DependencyMissingError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.djvu.ocr_pages import recognize_page
from audiodoc.document_engine.extractors.djvu.text_layer import read_pages
from audiodoc.document_engine.extractors.djvu.tools import find_djvu_tools
from audiodoc.document_engine.text_budget import StopReason

logger = logging.getLogger(__name__)


def _page_text(
    layer: str, file_path: Path, ddjvu: str | None, number: int, deadline: Deadline
) -> str:
    """Return the page's text layer, or its OCR text when the layer is empty."""
    text = layer.strip()
    if text:
        return text
    logger.info("DJVU page %s has no text layer; starting OCR", number)
    if ddjvu is None:
        raise DependencyMissingError
    return recognize_page(file_path, file_path.parent, ddjvu, number, deadline)


def extract_djvu(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield the section and text of each page that has text, reading pages lazily.

    The text layer of every page comes from one ``djvused`` call; a page without
    one is recognized only when the caller asks for more blocks. A text layer cut
    at its byte cap ends with an omission.
    """
    context.deadline.check()
    djvu = find_djvu_tools()
    if djvu.djvused is None:
        raise DependencyMissingError
    with tempfile.TemporaryDirectory() as temp_dir:
        file_path = Path(temp_dir) / "document.djvu"
        file_path.write_bytes(data)
        layer = read_pages(file_path, djvu.djvused, context.deadline)
        for number, page in enumerate(layer.pages, start=1):
            text = _page_text(page, file_path, djvu.ddjvu, number, context.deadline)
            if text:
                yield Section(SectionKind.PAGE, str(number))
                yield Paragraph(text)
        if layer.cut:
            yield Omission(StopReason.TEXT_LIMIT)


__all__ = ["extract_djvu"]
