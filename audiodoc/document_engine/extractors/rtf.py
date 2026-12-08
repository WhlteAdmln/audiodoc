# Copyright (c) 2026 Nikolai Zelensky
"""Extract readable text from Rich Text Format documents."""

from collections.abc import Generator
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable

from striprtf.striprtf import rtf_to_text

from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext


def extract_rtf(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield the plain text of an RTF document as one paragraph."""
    context.deadline.check()
    convert = cast("Callable[[str], str]", rtf_to_text)
    text = convert(data.decode("utf-8", errors="replace"))
    context.deadline.check()
    if text:
        yield Paragraph(text)
