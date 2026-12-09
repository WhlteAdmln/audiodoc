# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors lists."""

from audiodoc.document_engine.blocks import ListBlock, ListItem
from audiodoc.document_engine.extractors.lists import (
    MAX_LIST_LEVEL,
    LeveledItem,
    nested_lists,
)


def test_nests_an_item_under_the_item_of_a_lower_level_above_it() -> None:
    items = (
        LeveledItem(0, ordered=False, text="Obst"),
        LeveledItem(2, ordered=False, text="Quitte 3kg"),
    )

    lists = nested_lists(items)

    inner = ListBlock((ListItem("Quitte 3kg"),), ordered=False)
    expected = (ListBlock((ListItem("Obst", (inner,)),), ordered=False),)
    assert lists == expected, "an item did not nest under the item above it"


def test_keeps_an_item_without_a_lower_level_above_it_at_the_top() -> None:
    items = (
        LeveledItem(3, ordered=True, text="Vorspann"),
        LeveledItem(1, ordered=True, text="Hauptteil"),
    )

    lists = nested_lists(items)

    expected = (ListBlock((ListItem("Vorspann"), ListItem("Hauptteil")), ordered=True),)
    assert lists == expected, "an item without a parent left the top level"


def test_starts_a_new_list_where_the_type_changes() -> None:
    items = (
        LeveledItem(0, ordered=True, text="Schritt Ä"),
        LeveledItem(0, ordered=False, text="Hinweis #2"),
    )

    lists = nested_lists(items)

    expected = (
        ListBlock((ListItem("Schritt Ä"),), ordered=True),
        ListBlock((ListItem("Hinweis #2"),), ordered=False),
    )
    assert lists == expected, "items of two types shared one list"


def test_nests_a_level_above_the_cap_like_the_cap() -> None:
    items = (
        LeveledItem(MAX_LIST_LEVEL, ordered=False, text="tief"),
        LeveledItem(MAX_LIST_LEVEL + 40, ordered=False, text="tiefer"),
    )

    lists = nested_lists(items)

    expected = (ListBlock((ListItem("tief"), ListItem("tiefer")), ordered=False),)
    assert lists == expected, "a level above the cap did not count as the cap"


def test_nests_a_negative_level_like_the_first() -> None:
    items = (
        LeveledItem(-7, ordered=False, text="minus"),
        LeveledItem(0, ordered=False, text="null"),
    )

    lists = nested_lists(items)

    expected = (ListBlock((ListItem("minus"), ListItem("null")), ordered=False),)
    assert lists == expected, "a negative level did not count as the first"


def test_returns_no_lists_without_items() -> None:
    items: tuple[LeveledItem, ...] = ()

    lists = nested_lists(items)

    expected_empty: tuple[ListBlock, ...] = ()
    assert lists == expected_empty, "lists appeared without items"
