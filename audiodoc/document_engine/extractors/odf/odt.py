# Copyright (c) 2026 Nikolai Zelensky
"""Extract the headings, lists and paragraphs of an ODT document as blocks."""

from collections.abc import Iterator
from itertools import chain
from operator import attrgetter

from odf import teletype

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    MAX_HEADING_LEVEL,
    Block,
    Heading,
    Paragraph,
)
from audiodoc.document_engine.extractors.base import odf_attribute, odf_text_blocks
from audiodoc.document_engine.extractors.odf.lists import (
    LIST,
    LISTS,
    TEXT_NAMESPACE,
    OdfLists,
)

HEADING = (TEXT_NAMESPACE, "h")


def extract_odt(document: object, deadline: Deadline) -> Iterator[Block]:
    """Yield the headings, lists and paragraphs with text in document order.

    The body comes first; the page headers and footers of the styles follow it.
    """
    lists = OdfLists(document)
    for element in chain.from_iterable(
        odf_text_blocks(part, LISTS) for part in _parts(document)
    ):
        deadline.check()
        qname = attrgetter("qname")(element)
        if qname == LIST:
            yield from lists.blocks(element)
        elif text := teletype.extractText(element).strip():
            yield (
                Heading(_level(element), text) if qname == HEADING else Paragraph(text)
            )


def _level(heading: object) -> int:
    """Return the outline level of a heading from one to six, one if it has none."""
    level = int(str(odf_attribute(heading, "outlinelevel") or 1))
    return min(max(level, 1), MAX_HEADING_LEVEL)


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
