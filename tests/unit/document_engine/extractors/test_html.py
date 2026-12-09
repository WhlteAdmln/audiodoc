# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors html."""

from functools import reduce

import pytest

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Heading,
    ListBlock,
    ListItem,
    Paragraph,
    Quote,
    Table,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.html import extract_html
from audiodoc.document_engine.limits import MAX_LIST_DEPTH


def _blocks(data: bytes) -> list[Block]:
    return list(extract_html(data, DocumentContext(Deadline(10), "seite.html")))


@pytest.fixture(name="extracted_blocks")
def fixture_extracted_blocks() -> list[Block]:
    """Extract the blocks of a page with content and non-content elements."""
    data = (
        b"<html><body><h1>Visible</h1><script>secret()</script>"
        b"<style>.hidden{}</style><noscript>fallback</noscript>"
        b"<nav>Menu Startseite</nav><p>Text</p></body></html>"
    )
    return _blocks(data)


def test_html_yields_a_heading_and_a_paragraph_of_the_content(
    extracted_blocks: list[Block],
) -> None:
    expected_blocks: list[Block] = [Heading(1, "Visible"), Paragraph("Text")]
    assert extracted_blocks == expected_blocks, "the content blocks were not kept"


@pytest.mark.parametrize("hidden_text", ["secret", "fallback", ".hidden", "Menu"])
def test_html_removes_non_content_elements(
    extracted_blocks: list[Block],
    hidden_text: str,
) -> None:
    assert hidden_text not in repr(extracted_blocks), (
        f"non-content text {hidden_text!r} was extracted"
    )


@pytest.mark.parametrize(("tag", "level"), [("h2", 2), ("h4", 4), ("h6", 6)])
def test_html_turns_a_heading_tag_into_a_heading_of_its_level(
    tag: str, level: int
) -> None:
    title = "Gezeiten der Nordsee"
    blocks = _blocks(f"<{tag}>{title}</{tag}>".encode())
    expected_blocks: list[Block] = [Heading(level, title)]
    assert blocks == expected_blocks, f"<{tag}> did not become a level {level} heading"


def test_html_keeps_inline_elements_inside_their_sentence() -> None:
    blocks = _blocks(b"<p>Ein <b>kurzer</b> <i>und</i> klarer Satz</p>")
    expected_blocks: list[Block] = [Paragraph("Ein kurzer und klarer Satz")]
    assert blocks == expected_blocks, "an inline element split the sentence"


def test_html_keeps_the_text_of_a_link_without_its_address() -> None:
    blocks = _blocks(b'<p>Siehe <a href="https://example.org/b7">Anhang B</a>.</p>')
    expected_blocks: list[Block] = [Paragraph("Siehe Anhang B.")]
    assert blocks == expected_blocks, "the link text was lost or its address kept"


def test_html_collapses_whitespace_inside_a_paragraph() -> None:
    blocks = _blocks(b"<p>  Morgen\n\t  um   sieben  </p>")
    expected_blocks: list[Block] = [Paragraph("Morgen um sieben")]
    assert blocks == expected_blocks, (
        "the whitespace of the paragraph was not collapsed"
    )


def test_html_keeps_a_line_break_inside_a_paragraph() -> None:
    blocks = _blocks(b"<p>Hauptstra\xc3\x9fe 12<br/>24103 Kiel</p>")
    expected_blocks: list[Block] = [Paragraph("Hauptstraße 12\n24103 Kiel")]
    assert blocks == expected_blocks, "the line break was not kept"


def test_html_yields_a_paragraph_for_text_outside_paragraphs() -> None:
    blocks = _blocks(b"<div>Vorwort <em>kurz</em><p>Kapitel eins</p>Nachwort</div>")
    expected_blocks: list[Block] = [
        Paragraph("Vorwort kurz"),
        Paragraph("Kapitel eins"),
        Paragraph("Nachwort"),
    ]
    assert blocks == expected_blocks, "loose text did not become paragraphs"


def test_html_turns_an_unordered_list_into_nested_items() -> None:
    data = b"<ul><li>Obst<ul><li>Boskop</li><li>Elstar</li></ul></li><li>Brot</li></ul>"
    blocks = _blocks(data)
    expected_blocks: list[Block] = [
        ListBlock(
            (
                ListItem(
                    "Obst",
                    (
                        ListBlock(
                            (ListItem("Boskop"), ListItem("Elstar")), ordered=False
                        ),
                    ),
                ),
                ListItem("Brot"),
            ),
            ordered=False,
        )
    ]
    assert blocks == expected_blocks, "the unordered list lost its nesting"


def test_html_turns_an_ordered_list_into_an_ordered_list_block() -> None:
    blocks = _blocks(b"<ol><li>Teig kneten</li><li>Ofen auf 220 Grad</li></ol>")
    expected_blocks: list[Block] = [
        ListBlock(
            (ListItem("Teig kneten"), ListItem("Ofen auf 220 Grad")), ordered=True
        )
    ]
    assert blocks == expected_blocks, "the ordered list was not ordered"


def test_html_nests_a_list_placed_directly_in_a_list_under_the_previous_item() -> None:
    blocks = _blocks(b"<ul><li>Werkzeug</li><ul><li>Zange</li></ul></ul>")
    expected_blocks: list[Block] = [
        ListBlock(
            (ListItem("Werkzeug", (ListBlock((ListItem("Zange"),), ordered=False),)),),
            ordered=False,
        )
    ]
    assert blocks == expected_blocks, "the stray nested list was not nested"


def test_html_lifts_a_list_placed_first_in_a_list_to_its_items() -> None:
    blocks = _blocks(b"<ol><ul><li>Kreide</li></ul><li>Tafel</li></ol>")
    expected_blocks: list[Block] = [
        ListBlock((ListItem("Kreide"), ListItem("Tafel")), ordered=True)
    ]
    assert blocks == expected_blocks, "the leading stray list was not lifted"


def test_html_keeps_an_item_without_text_that_holds_a_nested_list() -> None:
    blocks = _blocks(b"<ul><li><ul><li>Rinde</li></ul></li></ul>")
    expected_blocks: list[Block] = [
        ListBlock(
            (ListItem("", (ListBlock((ListItem("Rinde"),), ordered=False),)),),
            ordered=False,
        )
    ]
    assert blocks == expected_blocks, "the item holding a nested list was dropped"


def test_html_joins_the_items_nested_deeper_than_the_list_depth_cap() -> None:
    depth = 5000
    texts = [f"Ebene {level}" for level in range(1, depth + 1)]
    data = "".join(f"<ul><li>{text}" for text in texts) + "</li></ul>" * depth
    deepest = ListBlock((ListItem(" ".join(texts[MAX_LIST_DEPTH:])),), ordered=False)
    outermost = reduce(
        lambda inner, text: ListBlock((ListItem(text, (inner,)),), ordered=False),
        reversed(texts[:MAX_LIST_DEPTH]),
        deepest,
    )
    blocks = _blocks(data.encode())
    expected_blocks: list[Block] = [outermost]
    assert blocks == expected_blocks, "items past the depth cap were not joined"


def test_html_keeps_the_type_of_an_ordered_list_nested_in_an_unordered_list() -> None:
    blocks = _blocks(b"<ul><li>Reise<ol><li>Pass</li><li>Visum</li></ol></li></ul>")
    nested = (ListBlock((ListItem("Pass"), ListItem("Visum")), ordered=True),)
    expected_blocks: list[Block] = [
        ListBlock((ListItem("Reise", nested),), ordered=False)
    ]
    assert blocks == expected_blocks, "the nested ordered list lost its type"


def test_html_keeps_the_type_of_an_unordered_list_nested_in_an_ordered_list() -> None:
    blocks = _blocks("<ol><li>Крок<ul><li>Mehl</li></ul></li></ol>".encode())
    nested = (ListBlock((ListItem("Mehl"),), ordered=False),)
    expected_blocks: list[Block] = [
        ListBlock((ListItem("Крок", nested),), ordered=True)
    ]
    assert blocks == expected_blocks, "the nested unordered list lost its type"


def test_html_keeps_the_type_of_a_list_placed_directly_in_a_list() -> None:
    blocks = _blocks(b"<ul><li>Garten</li><ol><li>Graben</li></ol></ul>")
    nested = (ListBlock((ListItem("Graben"),), ordered=True),)
    expected_blocks: list[Block] = [
        ListBlock((ListItem("Garten", nested),), ordered=False)
    ]
    assert blocks == expected_blocks, "the stray nested list lost its type"


def test_html_turns_a_table_into_rows_of_cell_texts() -> None:
    data = (
        b"<table><tr><td>Kiel</td><td>12 \xc2\xb0C</td></tr>"
        b"<tr><td>Bonn</td><td>17 \xc2\xb0C</td></tr></table>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Table((("Kiel", "12 °C"), ("Bonn", "17 °C")))]
    assert blocks == expected_blocks, "the table rows changed"


def test_html_puts_the_header_row_of_a_table_first() -> None:
    data = (
        b"<table><tbody><tr><td>Lachs</td><td>14,90</td></tr></tbody>"
        b"<thead><tr><th>Fisch</th><th>Preis</th></tr></thead></table>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Table((("Fisch", "Preis"), ("Lachs", "14,90")))]
    assert blocks == expected_blocks, "the header row was not the first row"


def test_html_skips_a_table_row_without_text() -> None:
    data = (
        b"<table><tr><td>Ahorn</td></tr><tr><td> </td></tr>"
        b"<tr><td>Buche</td></tr></table>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Table((("Ahorn",), ("Buche",)))]
    assert blocks == expected_blocks, "an empty table row was kept"


def test_html_yields_the_caption_of_a_table_before_it() -> None:
    data = b"<table><caption>Pegel 2026</caption><tr><td>Husum</td></tr></table>"
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Paragraph("Pegel 2026"), Table((("Husum",),))]
    assert blocks == expected_blocks, "the table caption was lost"


def test_html_turns_a_blockquote_into_a_quote_with_a_line_per_paragraph() -> None:
    blocks = _blocks(b"<blockquote><p>Wer wagt,</p><p>gewinnt.</p></blockquote>")
    expected_blocks: list[Block] = [Quote("Wer wagt,\ngewinnt.")]
    assert blocks == expected_blocks, "the blockquote did not become a quote"


def test_html_keeps_the_lines_and_indentation_of_preformatted_text() -> None:
    blocks = _blocks(b"<pre>\ndef tide():\n    return 6.2\n</pre>")
    expected_blocks: list[Block] = [Paragraph("def tide():\n    return 6.2")]
    assert blocks == expected_blocks, "the preformatted text lost its layout"


def test_html_uses_the_title_when_the_body_has_no_first_level_heading() -> None:
    data = (
        b"<html><head><title>Fahrplan Sylt</title></head>"
        b"<body><p>Ab 7:10</p></body></html>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Heading(1, "Fahrplan Sylt"), Paragraph("Ab 7:10")]
    assert blocks == expected_blocks, "the title did not become the heading"


def test_html_drops_the_title_when_the_body_has_a_first_level_heading() -> None:
    data = (
        b"<html><head><title>Wattenmeer | Portal</title></head>"
        b"<body><h1>Wattenmeer</h1></body></html>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Heading(1, "Wattenmeer")]
    assert blocks == expected_blocks, "the title appeared next to the first heading"


def test_html_reads_nesting_deeper_than_the_recursion_limit() -> None:
    depth = 5000
    data = b"<div>" * depth + b"<p>Tief unten</p>" + b"</div>" * depth
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Paragraph("Tief unten")]
    assert blocks == expected_blocks, "deeply nested HTML text was not extracted"


def test_html_yields_a_paragraph_for_a_page_of_bare_text() -> None:
    blocks = _blocks(b"Nur eine Zeile ohne Markup")
    expected_blocks: list[Block] = [Paragraph("Nur eine Zeile ohne Markup")]
    assert blocks == expected_blocks, "bare text did not become a paragraph"


def test_html_drops_comments() -> None:
    blocks = _blocks(b"<p>Freigegeben<!-- Entwurf 3 --></p>")
    expected_blocks: list[Block] = [Paragraph("Freigegeben")]
    assert blocks == expected_blocks, "a comment reached the text"


@pytest.mark.parametrize(
    "markup",
    [
        b"<ul><li> </li><li><b></b></li></ul>",
        b"<table><caption> </caption><tr><td> </td></tr></table>",
        b"<pre>\n  \n</pre>",
        b"<h2> </h2>",
        b"<blockquote><p></p></blockquote>",
    ],
    ids=["list", "table", "pre", "heading", "blockquote"],
)
def test_html_yields_nothing_for_an_element_without_text(markup: bytes) -> None:
    blocks = _blocks(markup)
    expected_empty: list[Block] = []
    assert blocks == expected_empty, "an element without text yielded a block"


def test_html_yields_nothing_for_a_page_without_text() -> None:
    blocks = _blocks(b"<html><body> <script>idle()</script> </body></html>")
    expected_empty: list[Block] = []
    assert blocks == expected_empty, "a page without text yielded a block"
