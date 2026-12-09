# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf odt."""

from functools import reduce

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Heading,
    ListBlock,
    ListItem,
    Paragraph,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.document_engine.extractors.odf.odt import extract_odt
from audiodoc.document_engine.limits import MAX_LIST_DEPTH
from tests.support.document_engine.builders import (
    create_odt,
    create_odt_blocks,
    create_odt_content,
)
from tests.support.document_engine.odf_documents import load_document


def _blocks(data: bytes) -> list[Block]:
    return list(extract_odf(data, "odt", DocumentContext(Deadline(10), "brief.odt")))


def test_odt_extracts_headings_and_paragraphs() -> None:
    blocks = _blocks(create_odt())

    expected_blocks: list[Block] = [
        Heading(1, "ODT test"),
        Paragraph("Document engine works!"),
    ]
    assert blocks == expected_blocks, "ODF dispatch lost headings or paragraphs"


def test_extract_odt_reads_a_loaded_document() -> None:
    document = load_document(create_odt())

    blocks = list(extract_odt(document, Deadline(10)))

    expected_blocks: list[Block] = [
        Heading(1, "ODT test"),
        Paragraph("Document engine works!"),
    ]
    assert blocks == expected_blocks, "the ODT extractor lost headings or paragraphs"


def test_odt_skips_a_paragraph_without_text() -> None:
    blocks = (("p", "Anlage 1"), ("p", "   "), ("h", "Schluss"))

    extracted = _blocks(create_odt_blocks(blocks))

    expected_blocks: list[Block] = [Paragraph("Anlage 1"), Heading(1, "Schluss")]
    assert extracted == expected_blocks, "a paragraph without text became a block"


def test_odt_keeps_headings_and_paragraphs_in_document_order() -> None:
    blocks = (
        ("h", "Глава первая"),
        ("p", "Утро в Твери."),
        ("h", "Chapter 2"),
        ("p", "Evening at Kirkwall."),
    )

    extracted = _blocks(create_odt_blocks(blocks))

    expected_blocks: list[Block] = [
        Heading(1, "Глава первая"),
        Paragraph("Утро в Твери."),
        Heading(1, "Chapter 2"),
        Paragraph("Evening at Kirkwall."),
    ]
    assert extracted == expected_blocks, "the ODT headings lost the document order"


def test_odt_keeps_a_list_item_between_the_headings_around_it() -> None:
    blocks = (("h", "Zutaten"), ("li", "200 g Mehl"), ("h", "Zubereitung"))

    extracted = _blocks(create_odt_blocks(blocks))

    expected_blocks: list[Block] = [
        Heading(1, "Zutaten"),
        ListBlock((ListItem("200 g Mehl"),), ordered=False),
        Heading(1, "Zubereitung"),
    ]
    assert extracted == expected_blocks, "the ODT list item lost the document order"


def _nested(depth: int, text: str) -> str:
    return reduce(
        lambda inner, _: (
            f"<text:list><text:list-item><text:p>{text}</text:p>{inner}"
            "</text:list-item></text:list>"
        ),
        range(depth),
        "",
    )


def test_odt_yields_a_heading_of_its_outline_level() -> None:
    body = '<text:h text:outline-level="3">Bilanz 2031</text:h>'

    blocks = _blocks(create_odt_content(body))

    expected_blocks: list[Block] = [Heading(3, "Bilanz 2031")]
    assert blocks == expected_blocks, "a heading did not keep its outline level"


def test_odt_caps_a_heading_below_the_sixth_level() -> None:
    body = '<text:h text:outline-level="9">Приложение Ж</text:h>'

    blocks = _blocks(create_odt_content(body))

    expected_blocks: list[Block] = [Heading(6, "Приложение Ж")]
    assert blocks == expected_blocks, "a deep heading was not capped at level six"


def test_odt_yields_a_first_level_heading_without_an_outline_level() -> None:
    body = "<text:h>Vorwort ohne Ebene</text:h>"

    blocks = _blocks(create_odt_content(body))

    expected_blocks: list[Block] = [Heading(1, "Vorwort ohne Ebene")]
    assert blocks == expected_blocks, "a heading without a level was not first-level"


def test_odt_numbers_a_list_with_a_number_style() -> None:
    styles = (
        '<text:list-style style:name="Z4"><text:list-level-style-number'
        ' text:level="1" style:num-format="1"/></text:list-style>'
    )
    body = (
        '<text:list text:style-name="Z4"><text:list-item><text:p>Teig kneten'
        "</text:p></text:list-item><text:list-item><text:p>Backen 40 min"
        "</text:p></text:list-item></text:list>"
    )

    blocks = _blocks(create_odt_content(body, styles))

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Teig kneten"), ListItem("Backen 40 min")), ordered=True)
    ]
    assert blocks == expected_blocks, "a list with a number style was not ordered"


def test_odt_bullets_a_number_style_without_a_number_format() -> None:
    styles = (
        '<text:list-style style:name="N0"><text:list-level-style-number'
        ' text:level="1" style:num-format=""/></text:list-style>'
    )
    body = (
        '<text:list text:style-name="N0"><text:list-item><text:p>Без номера'
        "</text:p></text:list-item></text:list>"
    )

    blocks = _blocks(create_odt_content(body, styles))

    expected_blocks: list[Block] = [ListBlock((ListItem("Без номера"),), ordered=False)]
    assert blocks == expected_blocks, "a level without a number format became ordered"


def test_odt_types_a_nested_list_by_the_level_of_the_outer_style() -> None:
    styles = (
        '<text:list-style style:name="M2"><text:list-level-style-number'
        ' text:level="1" style:num-format="I"/><text:list-level-style-bullet'
        ' text:level="2" text:bullet-char="•"/></text:list-style>'
    )
    body = (
        '<text:list text:style-name="M2"><text:list-item><text:p>Kapitel'
        "</text:p><text:list><text:list-item><text:p>Absatz ★</text:p>"
        "</text:list-item></text:list></text:list-item></text:list>"
    )

    blocks = _blocks(create_odt_content(body, styles))

    nested = ListBlock((ListItem("Absatz ★"),), ordered=False)
    expected_blocks: list[Block] = [
        ListBlock((ListItem("Kapitel", (nested,)),), ordered=True)
    ]
    assert blocks == expected_blocks, "a nested list did not take its level style"


def test_odt_types_a_nested_list_by_its_own_style() -> None:
    styles = (
        '<text:list-style style:name="B1"><text:list-level-style-bullet'
        ' text:level="1" text:bullet-char="-"/></text:list-style>'
        '<text:list-style style:name="Q7"><text:list-level-style-number'
        ' text:level="2" style:num-format="a"/></text:list-style>'
    )
    body = (
        '<text:list text:style-name="B1"><text:list-item><text:p>Obst</text:p>'
        '<text:list text:style-name="Q7"><text:list-item><text:p>Kiwi</text:p>'
        "</text:list-item></text:list></text:list-item></text:list>"
    )

    blocks = _blocks(create_odt_content(body, styles))

    nested = ListBlock((ListItem("Kiwi"),), ordered=True)
    expected_blocks: list[Block] = [
        ListBlock((ListItem("Obst", (nested,)),), ordered=False)
    ]
    assert blocks == expected_blocks, "a nested list ignored its own style"


def test_odt_joins_the_paragraphs_of_a_list_item() -> None:
    body = (
        "<text:list><text:list-item><text:p>Erste Zeile</text:p>"
        "<text:p>zweite Zeile 2</text:p></text:list-item></text:list>"
    )

    blocks = _blocks(create_odt_content(body))

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Erste Zeile zweite Zeile 2"),), ordered=False)
    ]
    assert blocks == expected_blocks, "the paragraphs of a list item were not joined"


def test_odt_keeps_a_list_header_as_an_item() -> None:
    body = (
        "<text:list><text:list-header><text:p>Übersicht</text:p></text:list-header>"
        "<text:list-item><text:p>Punkt 1</text:p></text:list-item></text:list>"
    )

    blocks = _blocks(create_odt_content(body))

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Übersicht"), ListItem("Punkt 1")), ordered=False)
    ]
    assert blocks == expected_blocks, "a list header was not kept as an item"


def test_odt_skips_a_list_item_without_text() -> None:
    body = (
        "<text:list><text:list-item><text:p>  </text:p></text:list-item>"
        "<text:list-item><text:p>Rest 3</text:p></text:list-item></text:list>"
    )

    blocks = _blocks(create_odt_content(body))

    expected_blocks: list[Block] = [ListBlock((ListItem("Rest 3"),), ordered=False)]
    assert blocks == expected_blocks, "a list item without text became an item"


def test_odt_skips_a_list_without_text() -> None:
    body = "<text:list><text:list-item><text:p/></text:list-item></text:list>"

    blocks = _blocks(create_odt_content(body))

    expected_empty: list[Block] = []
    assert blocks == expected_empty, "a list without text became a block"


def test_odt_yields_a_list_deeper_than_the_cap_as_one_item() -> None:
    body = _nested(MAX_LIST_DEPTH + 2, "x9")

    blocks = _blocks(create_odt_content(body))

    deepest = ListBlock((ListItem("x9 x9"),), ordered=False)
    expected_blocks: list[Block] = [
        reduce(
            lambda inner, _: ListBlock((ListItem("x9", (inner,)),), ordered=False),
            range(MAX_LIST_DEPTH - 1),
            ListBlock((ListItem("x9", (deepest,)),), ordered=False),
        )
    ]
    assert blocks == expected_blocks, "a list deeper than the cap was not one item"
