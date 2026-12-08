# Copyright (c) 2026 Nikolai Zelensky
"""Extract the headings and paragraphs of an ODT document as paragraph blocks."""

from collections.abc import Iterator
from itertools import chain
from operator import attrgetter

from odf import teletype

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import odf_text_blocks


def extract_odt(document: object, deadline: Deadline) -> Iterator[Block]:
    """Yield a paragraph for each ODT heading and paragraph with text in order.

    The body comes first; the page headers and footers of the styles follow it.
    """
    for element in chain.from_iterable(
        odf_text_blocks(part) for part in _parts(document)
    ):
        deadline.check()
        if text := teletype.extractText(element).strip():
            yield Paragraph(text)


def _parts(document: object) -> list[object]:
    """Return the document body followed by the other top-level parts."""
    body = attrgetter("body")(document)
    return [
        body,
        *(
            part
            for part in attrgetter("topnode.childNodes")(document)
            if part is not body
        ),
    ]
