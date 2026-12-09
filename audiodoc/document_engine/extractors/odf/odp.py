# Copyright (c) 2026 Nikolai Zelensky
"""Extract the titles, outlines, text and speaker notes of an ODP presentation."""

from collections.abc import Iterable, Iterator
from operator import attrgetter

from odf import teletype
from odf.draw import Page

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    SLIDE_TITLE_LEVEL,
    Block,
    Heading,
    Note,
    Paragraph,
    Section,
    SectionKind,
)
from audiodoc.document_engine.extractors.base import (
    odf_attribute,
    odf_elements,
    odf_text_blocks,
)
from audiodoc.document_engine.extractors.odf.lists import LIST, LISTS, OdfLists

FRAME = ("urn:oasis:names:tc:opendocument:xmlns:drawing:1.0", "frame")
NOTES = ("urn:oasis:names:tc:opendocument:xmlns:presentation:1.0", "notes")
UNITS = frozenset({FRAME, NOTES})
TITLE_CLASS = "title"
OUTLINE_CLASS = "outline"


def extract_odp(document: object, deadline: Deadline) -> Iterator[Block]:
    """Yield a section for each slide, followed by its blocks in document order.

    A title frame is a heading, a list of an outline frame a list and the speaker
    notes a note; every other heading or paragraph with text is a paragraph.
    """
    lists = OdfLists(document)
    for number, page in enumerate(odf_elements(document, Page), start=1):
        deadline.check()
        yield Section(SectionKind.SLIDE, str(number))
        for element in odf_text_blocks(page, UNITS):
            deadline.check()
            yield from _blocks(element, lists)


def _blocks(element: object, lists: OdfLists) -> Iterator[Block]:
    """Yield the blocks of a frame, of speaker notes or of a paragraph."""
    qname = attrgetter("qname")(element)
    if qname == FRAME:
        yield from _frame(element, lists)
    elif qname == NOTES:
        yield from _note(element)
    else:
        yield from _paragraph(element)


def _frame(frame: object, lists: OdfLists) -> Iterator[Block]:
    """Yield a title frame as a heading and the blocks of any other frame.

    Only an outline frame keeps its lists; the list items of other frames stay
    paragraphs.
    """
    kind = odf_attribute(frame, "class")
    if kind == TITLE_CLASS:
        yield from _title(frame)
    elif kind == OUTLINE_CLASS:
        for part in odf_text_blocks(frame, LISTS):
            listed = attrgetter("qname")(part) == LIST
            yield from lists.blocks(part) if listed else _paragraph(part)
    else:
        for part in odf_text_blocks(frame):
            yield from _paragraph(part)


def _paragraph(element: object) -> Iterator[Paragraph]:
    """Yield a heading or paragraph with text as a paragraph."""
    if text := teletype.extractText(element).strip():
        yield Paragraph(text)


def _title(frame: object) -> Iterator[Heading]:
    """Yield a title frame with text as a heading of its lines joined by spaces."""
    if text := " ".join(_lines(odf_text_blocks(frame))):
        yield Heading(SLIDE_TITLE_LEVEL, text)


def _note(notes: object) -> Iterator[Note]:
    """Yield speaker notes with text as a note with one line for each paragraph."""
    if text := "\n".join(_lines(odf_text_blocks(notes))):
        yield Note(text)


def _lines(paragraphs: Iterable[object]) -> Iterator[str]:
    """Yield the text of each paragraph with text, its whitespace runs as spaces."""
    for paragraph in paragraphs:
        if text := " ".join(teletype.extractText(paragraph).split()):
            yield text
