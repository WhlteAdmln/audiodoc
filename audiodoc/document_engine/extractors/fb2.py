# Copyright (c) 2026 Nikolai Zelensky
"""Extract headings, paragraphs, quotations and tables from FictionBook 2 documents."""

import xml.etree.ElementTree as ET
from collections.abc import Generator, Iterator
from dataclasses import dataclass

from audiodoc.document_engine.blocks import (
    MAX_HEADING_LEVEL,
    Block,
    Heading,
    Paragraph,
    Quote,
    Table,
)
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.guards.xml_safe import parse_xml
from audiodoc.document_engine.messages import ERROR_MESSAGES

BODY_TAG = "body"
SECTION_TAG = "section"
TITLE_TAG = "title"
TABLE_TAG = "table"
ROW_TAG = "tr"
TITLE_INFO_TAG = "title-info"
BOOK_TITLE_TAG = "book-title"
QUOTE_TAGS = frozenset({"epigraph", "cite"})
LINE_TAGS = frozenset({"p", "v", "subtitle", "text-author", "date"})
PARAGRAPH_TAGS = LINE_TAGS | {TITLE_TAG}


class _MissingFb2BodyError(DocumentRejectedError):
    """Raised when an FB2 document does not contain a body element."""

    public_message = ERROR_MESSAGES["missing_fb2_body"]


@dataclass(frozen=True)
class _Node:
    """An element waiting to be read and the heading level of a title directly in it.

    The level is zero outside bodies and sections, where a title is a paragraph.
    """

    element: ET.Element
    level: int


def _tag(element: ET.Element) -> str:
    """Return the tag of an element without its namespace."""
    return element.tag.split("}")[-1]


def _lines(element: ET.Element) -> list[str]:
    """Return the stripped texts of the paragraphs and verses in an element.

    An element without them is one line.
    """
    leaves = [item for item in element.iter() if _tag(item) in LINE_TAGS]
    return [
        text
        for leaf in leaves or [element]
        if (text := "".join(leaf.itertext()).strip())
    ]


def _book_title(root: ET.Element) -> str:
    """Return the title of the book from its title info, or an empty string."""
    infos = (item for item in root.iter() if _tag(item) == TITLE_INFO_TAG)
    titles = (
        child for info in infos for child in info if _tag(child) == BOOK_TITLE_TAG
    )
    return next((" ".join(_lines(title)) for title in titles), "")


def _table(element: ET.Element) -> Iterator[Block]:
    """Yield the table of the rows with text, if any."""
    rows = (
        tuple("".join(cell.itertext()).strip() for cell in row)
        for row in element
        if _tag(row) == ROW_TAG
    )
    if body := tuple(row for row in rows if any(row)):
        yield Table(body)


def _push_contents(pending: list[_Node | Block], node: _Node) -> None:
    """Push the text, children and tails of an element so they pop in order.

    A body or section gives its own level to its titles and the next level to its
    sections.
    """
    container = _tag(node.element) in {BODY_TAG, SECTION_TAG}
    level = node.level if container else 0
    for child in reversed(node.element):
        if child.tail and child.tail.strip():
            pending.append(Paragraph(child.tail.strip()))
        child_level = (
            min(level + 1, MAX_HEADING_LEVEL) if _tag(child) == SECTION_TAG else level
        )
        pending.append(_Node(child, child_level))
    if node.element.text and node.element.text.strip():
        pending.append(Paragraph(node.element.text.strip()))


def _node_blocks(node: _Node) -> Iterator[Block]:
    """Yield the blocks of a title, quotation, table or paragraph element."""
    tag = _tag(node.element)
    if tag == TABLE_TAG:
        yield from _table(node.element)
    elif lines := _lines(node.element):
        yield _text_block(tag, node.level, lines)


def _text_block(tag: str, level: int, lines: list[str]) -> Block:
    """Return the quote, heading or paragraph of the lines of an element."""
    if tag in QUOTE_TAGS:
        return Quote("\n".join(lines))
    if tag == TITLE_TAG and level:
        return Heading(level, " ".join(lines))
    return Paragraph(" ".join(lines))


def _body_blocks(body: ET.Element) -> Iterator[Block]:
    """Yield the blocks of a body in document order without building the whole text.

    The walk keeps its own stack, so the nesting depth is not bound by the Python
    recursion limit.
    """
    pending: list[_Node | Block] = [_Node(body, 1)]
    while pending:
        item = pending.pop()
        if not isinstance(item, _Node):
            yield item
        elif _tag(item.element) in QUOTE_TAGS | PARAGRAPH_TAGS | {TABLE_TAG}:
            yield from _node_blocks(item)
        else:
            _push_contents(pending, item)


def extract_fb2(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield the book title as a heading, then the blocks of the bodies in order.

    Body and section titles become headings by their depth, epigraphs and
    citations become quotes, and paragraphs, subtitles and verses become paragraphs.
    """
    root = parse_xml(data)
    bodies = [item for item in root.iter() if _tag(item) == BODY_TAG]
    if not bodies:
        raise _MissingFb2BodyError
    if title := _book_title(root):
        yield Heading(1, title)
    for body in bodies:
        for block in _body_blocks(body):
            context.deadline.check()
            yield block
