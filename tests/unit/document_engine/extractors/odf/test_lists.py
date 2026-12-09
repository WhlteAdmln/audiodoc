# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf lists."""

from odf.text import List

from audiodoc.document_engine.blocks import ListBlock, ListItem
from audiodoc.document_engine.extractors.base import odf_elements
from audiodoc.document_engine.extractors.odf.lists import OdfLists
from tests.support.document_engine.builders import create_odt_content
from tests.support.document_engine.odf_documents import load_document


def _lists(body: str, styles: str = "") -> tuple[ListBlock, ...]:
    document = load_document(create_odt_content(body, styles))
    return OdfLists(document).blocks(next(iter(odf_elements(document, List))))


def test_numbers_a_list_with_a_number_style() -> None:
    styles = (
        '<text:list-style style:name="K8"><text:list-level-style-number'
        ' text:level="1" style:num-format="i"/></text:list-style>'
    )
    body = (
        '<text:list text:style-name="K8"><text:list-item><text:p>Anfahrt 7 km'
        "</text:p></text:list-item></text:list>"
    )

    lists = _lists(body, styles)

    expected = (ListBlock((ListItem("Anfahrt 7 km"),), ordered=True),)
    assert lists == expected, "a list with a number style was not ordered"


def test_bullets_a_list_without_a_style() -> None:
    body = (
        "<text:list><text:list-item><text:p>Ящик №5</text:p></text:list-item>"
        "</text:list>"
    )

    lists = _lists(body)

    expected = (ListBlock((ListItem("Ящик №5"),), ordered=False),)
    assert lists == expected, "a list without a style was not bulleted"


def test_types_a_nested_list_by_the_level_of_the_outer_style() -> None:
    styles = (
        '<text:list-style style:name="W3"><text:list-level-style-bullet'
        ' text:level="1" text:bullet-char="*"/><text:list-level-style-number'
        ' text:level="2" style:num-format="A"/></text:list-style>'
    )
    body = (
        '<text:list text:style-name="W3"><text:list-item><text:p>Gruppe β'
        "</text:p><text:list><text:list-item><text:p>Mitglied 12</text:p>"
        "</text:list-item></text:list></text:list-item></text:list>"
    )

    lists = _lists(body, styles)

    nested = ListBlock((ListItem("Mitglied 12"),), ordered=True)
    expected = (ListBlock((ListItem("Gruppe β", (nested,)),), ordered=False),)
    assert lists == expected, "a nested list did not take the level of the outer style"
