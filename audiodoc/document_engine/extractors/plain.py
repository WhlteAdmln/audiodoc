# Copyright (c) 2026 Nikolai Zelensky
"""Extract plain text and Markdown."""

from collections.abc import Generator

from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.text_encoding import decode_text


def extract_plain(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield the decoded TXT or Markdown text as one paragraph."""
    context.deadline.check()
    if text := decode_text(data):
        yield Paragraph(text)
