# Copyright (c) 2026 Nikolai Zelensky
"""Nest the list items that a format keeps as a flat run of leveled paragraphs."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby

from audiodoc.document_engine.blocks import ListBlock, ListItem

MAX_LIST_LEVEL = 8


@dataclass(frozen=True)
class LeveledItem:
    """A list item with its level from zero and whether its list is numbered.

    Word and PowerPoint keep a list as consecutive paragraphs that each carry a
    level instead of a tree, so the level alone decides where an item nests.
    """

    level: int
    ordered: bool
    text: str


def nested_lists(items: Sequence[LeveledItem]) -> tuple[ListBlock, ...]:
    """Return the lists of items, each item nested under the last one above it.

    An item nests under the last earlier item of a lower level; one without such an
    item stays at the top. Items of one type in a row share a list. A level below
    zero counts as zero and one above MAX_LIST_LEVEL as that level, which bounds the
    recursion.
    """
    nodes: list[tuple[bool, ListItem]] = []
    start = 0
    while start < len(items):
        head = items[start]
        end = next(
            (
                index
                for index in range(start + 1, len(items))
                if _level(items[index]) <= _level(head)
            ),
            len(items),
        )
        nodes.append(
            (head.ordered, ListItem(head.text, nested_lists(items[start + 1 : end])))
        )
        start = end
    return tuple(
        ListBlock(tuple(item for _, item in group), ordered)
        for ordered, group in groupby(nodes, key=lambda pair: pair[0])
    )


def _level(item: LeveledItem) -> int:
    """Return the level of an item, held between zero and MAX_LIST_LEVEL."""
    return min(max(item.level, 0), MAX_LIST_LEVEL)
