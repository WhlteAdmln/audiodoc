# Copyright (c) 2026 Nikolai Zelensky
"""Extract DJVU text with bounded tools and page-by-page OCR fallback."""

import logging
import tempfile
from pathlib import Path

from audiodoc.common.deadline import Deadline
from audiodoc.document_engine.extractors.base import ExtractContext, make_context
from audiodoc.document_engine.extractors.djvu.ocr_pages import (
    extract_ocr_pages,
    get_page_count,
)
from audiodoc.document_engine.extractors.djvu.text_layer import extract_text_layer
from audiodoc.document_engine.extractors.djvu.tools import (
    find_djvu_tools,
    require_djvutxt,
)
from audiodoc.errors.documents import DependencyMissingError

logger = logging.getLogger(__name__)


def extract_djvu(
    data: bytes,
    *,
    context: ExtractContext | None = None,
    deadline: Deadline | None = None,
) -> str:
    """Check the page limit, extract the text layer, then fall back to OCR."""
    ctx = make_context(context, deadline=deadline)
    ctx.check()
    tools = find_djvu_tools()
    djvutxt = require_djvutxt(tools)
    if tools.djvused is None:
        raise DependencyMissingError

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        file_path = temp_path / "document.djvu"
        file_path.write_bytes(data)

        page_count = get_page_count(file_path, tools.djvused, context=ctx)
        text = extract_text_layer(file_path, djvutxt, context=ctx)
        if text:
            return ctx.budget.add(text)

        logger.info("DJVU has no text layer; starting OCR")
        if tools.ddjvu is None:
            raise DependencyMissingError
        return extract_ocr_pages(
            file_path,
            temp_path,
            tools.ddjvu,
            page_count,
            context=ctx,
        )


__all__ = ["extract_djvu"]
