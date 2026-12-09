# Copyright (c) 2026 Nikolai Zelensky
"""Read the lists of an OpenDocument document as nested, typed list blocks."""

from collections.abc import Iterable
from operator import attrgetter

from odf import teletype
from odf.text import ListStyle

from audiodoc.document_engine.blocks import ListBlock, ListItem
from audiodoc.document_engine.extractors.base import (
    odf_attribute,
    odf_children,
    odf_elements,
    odf_text_blocks,
)
from audiodoc.document_engine.limits import MAX_LIST_DEPTH

TEXT_NAMESPACE = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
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


class OdfLists:
    """The lists of one OpenDocument document, typed by its list styles.

    ODT and ODP keep a list as the same text:list tree, so both read it here. The
    list styles are read once, so a list costs a few dictionary lookups.
    """

    def __init__(self, document: object) -> None:
        """Read the list styles of a document."""
        self._ordered = _ordered_levels(document)

    def blocks(self, element: object) -> tuple[ListBlock, ...]:
        """Return the list of a text:list element with the lists nested in it."""
        return _lists((element,), "", 1, self._ordered)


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
