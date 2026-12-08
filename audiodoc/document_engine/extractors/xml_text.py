# Copyright (c) 2026 Nikolai Zelensky
"""Extract non-empty text nodes from XML."""

from collections.abc import Generator

from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.guards.xml_safe import parse_xml


def extract_xml_text(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield a paragraph for each stripped text node in document order."""
    root = parse_xml(data)
    for text in root.itertext():
        context.deadline.check()
        if stripped := text.strip():
            yield Paragraph(stripped)
