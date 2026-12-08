# Copyright (c) 2026 Nikolai Zelensky
"""Extract readable text from HTML without scripts, styles, and navigation."""

from collections.abc import Generator

from bs4 import BeautifulSoup

from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext


def extract_html(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield the text of the page as one paragraph, a line per text node."""
    context.deadline.check()
    soup = BeautifulSoup(data, "html.parser")
    for element in soup(["script", "style", "noscript", "nav"]):
        element.decompose()
    context.deadline.check()
    if text := soup.get_text(separator="\n", strip=True):
        yield Paragraph(text)
