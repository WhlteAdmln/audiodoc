# Copyright (c) 2026 Nikolai Zelensky
"""Extract the slide text of an OpenDocument Presentation as blocks."""

from collections.abc import Iterator

from odf import teletype
from odf.draw import Page

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph, Section, SectionKind
from audiodoc.document_engine.extractors.base import odf_elements, odf_text_blocks


def extract_odp(document: object, deadline: Deadline) -> Iterator[Block]:
    """Yield a section for each slide, followed by its headings and paragraphs."""
    for number, page in enumerate(odf_elements(document, Page), start=1):
        deadline.check()
        yield Section(SectionKind.SLIDE, str(number))
        for paragraph in odf_text_blocks(page):
            deadline.check()
            if text := teletype.extractText(paragraph).strip():
                yield Paragraph(text)
