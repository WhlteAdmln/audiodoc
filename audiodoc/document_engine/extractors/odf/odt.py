# Copyright (c) 2026 Nikolai Zelensky
"""Extract the headings, lists and paragraphs of an ODT document as blocks."""

from collections.abc import Iterable, Iterator
from itertools import chain
from operator import attrgetter

from odf import teletype
from odf.text import ListStyle

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    MAX_HEADING_LEVEL,
    Block,
    Heading,
    ListBlock,
    ListItem,
    Paragraph,
)
from audiodoc.document_engine.extractors.base import (
    odf_attribute,
    odf_children,
    odf_elements,
    odf_text_blocks,
)
from audiodoc.document_engine.limits import MAX_LIST_DEPTH

TEXT_NAMESPACE = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
HEADING = (TEXT_NAMESPACE, "h")
LIST = (TEXT_NAMESPACE, "list")
LISTS = frozenset({LIST})
ITEMS = frozenset((TEXT_NAMESPACE, name) for name in ("list-item", "list-header"))
ITEM_TEXTS = frozenset((TEXT_NAMESPACE, name) for name in ("p", "h"))
NUMBER_STYLE = (TEXT_NAMESPACE, "list-level-style-number")
LEVEL_STYLES = frozenset(
    (TEXT_NAMESPACE, f"list-level-style-{kind}")
    for kind in ("number", "bullet", "image")
)
_LevelTypes = dict[tuple[str, int], bool]


def extract_odt(document: object, deadline: Deadline) -> Iterator[Block]:
    """Yield the headings, lists and paragraphs with text in document order.

    The body comes first; the page headers and footers of the styles follow it.
    """
    ordered = _ordered_levels(document)
    for element in chain.from_iterable(
        odf_text_blocks(part, LISTS) for part in _parts(document)
    ):
        deadline.check()
        qname = attrgetter("qname")(element)
        if qname == LIST:
            yield from _lists((element,), "", 1, ordered)
        elif text := teletype.extractText(element).strip():
            yield (
                Heading(_level(element), text) if qname == HEADING else Paragraph(text)
            )


def _level(heading: object) -> int:
    """Return the outline level of a heading from one to six, one if it has none."""
    level = int(str(odf_attribute(heading, "outlinelevel") or 1))
    return min(max(level, 1), MAX_HEADING_LEVEL)


def _lists(
    elements: Iterable[object], style: str, depth: int, ordered: _LevelTypes
) -> tuple[ListBlock, ...]:
    """Return the lists with items at a depth, typed by their style at that depth.

    A list without a style of its own takes the style of the list around it.
    """
    blocks: list[ListBlock] = []
    for element in elements:
        name = str(odf_attribute(element, "stylename") or style)
        if items := _items(element, name, depth, ordered):
            blocks.append(ListBlock(items, ordered.get((name, depth), False)))
    return tuple(blocks)


def _items(
    element: object, style: str, depth: int, ordered: _LevelTypes
) -> tuple[ListItem, ...]:
    """Return the items of a list with text or nested lists.

    The paragraphs of an item are joined by spaces. A list deeper than the depth
    cap is one item with its whole text, which also bounds the recursion.
    """
    if depth > MAX_LIST_DEPTH:
        text = _joined(odf_text_blocks(element))
        return (ListItem(text),) if text else ()
    items: list[ListItem] = []
    for item in _children(element, ITEMS):
        text = _joined(_children(item, ITEM_TEXTS))
        lists = _lists(_children(item, LISTS), style, depth + 1, ordered)
        if text or lists:
            items.append(ListItem(text, lists))
    return tuple(items)


def _joined(paragraphs: Iterable[object]) -> str:
    """Return the stripped texts of paragraphs with text joined by spaces."""
    return " ".join(
        text
        for paragraph in paragraphs
        if (text := teletype.extractText(paragraph).strip())
    )


def _children(element: object, names: frozenset[tuple[str, str]]) -> list[object]:
    """Return the child elements of the given names in document order."""
    return [
        child
        for child in reversed(odf_children(element))
        if attrgetter("qname")(child) in names
    ]


def _ordered_levels(document: object) -> _LevelTypes:
    """Return whether each level of each list style is numbered.

    A number style without a number format shows no number.
    """
    return {
        (
            str(odf_attribute(style, "name")),
            int(str(odf_attribute(level, "level") or 1)),
        ): attrgetter("qname")(level) == NUMBER_STYLE
        and bool(odf_attribute(level, "numformat"))
        for style in odf_elements(document, ListStyle)
        for level in _children(style, LEVEL_STYLES)
    }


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
