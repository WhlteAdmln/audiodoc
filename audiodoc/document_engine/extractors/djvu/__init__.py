# Copyright (c) 2026 Nikolai Zelensky
"""Extract DJVU text page by page, recognizing pages without a text layer."""

import logging
import tempfile
from pathlib import Path

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.errors.documents import DependencyMissingError
from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    make_context,
)
from audiodoc.document_engine.extractors.djvu.ocr_pages import recognize_page
from audiodoc.document_engine.extractors.djvu.text_layer import read_pages
from audiodoc.document_engine.extractors.djvu.tools import find_djvu_tools
from audiodoc.document_engine.messages import EXTRACTION_MESSAGES
from audiodoc.document_engine.text_budget import StopReason

logger = logging.getLogger(__name__)


def _page_text(
    layer: str, file_path: Path, ddjvu: str | None, number: int, ctx: ExtractContext
) -> str:
    """Return the page's text layer, or its OCR text when the layer is empty."""
    text = layer.strip()
    if text:
        return text
    logger.info("DJVU page %s has no text layer; starting OCR", number)
    if ddjvu is None:
        raise DependencyMissingError
    return recognize_page(file_path, file_path.parent, ddjvu, number, ctx)


def extract_djvu(
    data: bytes,
    *,
    context: ExtractContext | None = None,
    deadline: Deadline | None = None,
) -> str:
    """Read the text layer of each page and recognize the pages without one."""
    ctx = make_context(context, deadline=deadline)
    ctx.check()
    djvu = find_djvu_tools()
    if djvu.djvused is None:
        raise DependencyMissingError
    result: list[str] = []
    with tempfile.TemporaryDirectory() as temp_dir:
        file_path = Path(temp_dir) / "document.djvu"
        file_path.write_bytes(data)
        pages = read_pages(file_path, djvu.djvused, ctx)
        for number, layer in enumerate(pages, start=1):
            text = _page_text(layer, file_path, djvu.ddjvu, number, ctx)
            if text:
                add_chunk(
                    result,
                    ctx,
                    EXTRACTION_MESSAGES["djvu_page_label"].format(index=number) + text,
                    separator_length=2,
                )
            if ctx.budget.exhausted:
                if number < len(pages):
                    ctx.budget.mark_truncated(StopReason.PAGE_LIMIT)
                break
    return "\n\n".join(result)


__all__ = ["extract_djvu"]
