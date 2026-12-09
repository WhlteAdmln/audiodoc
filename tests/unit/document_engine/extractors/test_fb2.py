# Copyright (c) 2026 Nikolai Zelensky
"""Unit tests for the FB2 extractor."""

import pytest

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Heading, Paragraph, Quote, Table
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.fb2 import extract_fb2
from tests.support.document_engine.builders import create_fb2


def _blocks(data: bytes) -> list[Block]:
    return list(extract_fb2(data, DocumentContext(Deadline(10), "skazka.fb2")))


def _book(body: str) -> bytes:
    return f"<FictionBook><body>{body}</body></FictionBook>".encode()


def test_fb2_extracts_titles_paragraphs_and_nested_text() -> None:
    blocks = _blocks(create_fb2())
    expected_blocks: list[Block] = [
        Heading(1, "FB2 test"),
        Heading(2, "FB2 test"),
        Paragraph("Document engine works!"),
        Paragraph("Text with emphasis preserved."),
    ]
    assert blocks == expected_blocks, "titles, paragraphs or nested text were lost"


def test_fb2_ignores_the_book_title_outside_the_title_info() -> None:
    data = (
        "<FictionBook><description><src-title-info><book-title>Война и мир"
        "</book-title></src-title-info></description>"
        "<body><p>Глава первая</p></body></FictionBook>"
    ).encode()
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Paragraph("Глава первая")]
    assert blocks == expected_blocks, "the title of the source book became a heading"


def test_fb2_turns_the_title_of_a_body_into_a_first_level_heading() -> None:
    data = _book("<title><p>Примечания</p></title><p>Сноска 4</p>")
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Heading(1, "Примечания"), Paragraph("Сноска 4")]
    assert blocks == expected_blocks, "the body title did not become a heading"


def test_fb2_levels_section_titles_by_their_depth() -> None:
    data = _book(
        "<section><title><p>Часть I</p></title>"
        "<section><title><p>Глава 3</p></title><p>Утро</p></section></section>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [
        Heading(2, "Часть I"),
        Heading(3, "Глава 3"),
        Paragraph("Утро"),
    ]
    assert blocks == expected_blocks, "the section titles did not follow their depth"


def test_fb2_caps_the_level_of_a_deep_section_title_at_six() -> None:
    depth = 9
    title = "<title><p>Дно</p></title>"
    data = _book("<section>" * depth + title + "</section>" * depth)
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Heading(6, "Дно")]
    assert blocks == expected_blocks, "a deep section title passed level six"


def test_fb2_joins_the_paragraphs_of_a_title_into_one_heading() -> None:
    data = _book("<section><title><p>Глава 7</p><p>Буря</p></title></section>")
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Heading(2, "Глава 7 Буря")]
    assert blocks == expected_blocks, "the title paragraphs were not one heading"


@pytest.mark.parametrize("tag", ["epigraph", "cite"])
def test_fb2_turns_a_quotation_into_a_quote_with_a_line_per_paragraph(
    tag: str,
) -> None:
    data = _book(
        f"<section><{tag}><p>Всё смешалось</p><p>в доме Облонских.</p>"
        f"<text-author>Л. Толстой</text-author></{tag}></section>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [
        Quote("Всё смешалось\nв доме Облонских.\nЛ. Толстой")
    ]
    assert blocks == expected_blocks, f"<{tag}> did not become a quote"


def test_fb2_yields_a_paragraph_for_each_verse_of_a_poem() -> None:
    data = _book(
        "<section><poem><title><p>Парус</p></title><stanza>"
        "<v>Белеет парус одинокой</v><v>В тумане моря голубом</v>"
        "</stanza></poem></section>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [
        Paragraph("Парус"),
        Paragraph("Белеет парус одинокой"),
        Paragraph("В тумане моря голубом"),
    ]
    assert blocks == expected_blocks, "the poem verses were not paragraphs"


def test_fb2_turns_a_table_into_rows_of_cell_texts() -> None:
    data = _book(
        "<section><table><tr><th>Город</th><th>Год</th></tr>"
        "<tr><td>Тверь</td><td>1135</td></tr><tr><td> </td></tr></table></section>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Table((("Город", "Год"), ("Тверь", "1135")))]
    assert blocks == expected_blocks, "the FB2 table rows changed"


def test_fb2_skips_a_table_without_text() -> None:
    data = _book("<section><table><tr><td>  </td></tr></table></section>")
    blocks = _blocks(data)
    expected_empty: list[Block] = []
    assert blocks == expected_empty, "a table without text yielded a block"


def test_fb2_without_body_is_rejected() -> None:
    data = b"<FictionBook><description /></FictionBook>"
    with pytest.raises(DocumentRejectedError) as caught:
        _blocks(data)
    expected_message = "\u0412 FB2 не найдено содержимое книги"
    assert str(caught.value) == expected_message, "FB2 without a body was accepted"


def test_fb2_reads_every_body_in_document_order() -> None:
    data = (
        "<FictionBook><body><p>Сказка</p></body>"
        "<body name='notes'><p>Примечание 1</p></body></FictionBook>"
    ).encode()
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Paragraph("Сказка"), Paragraph("Примечание 1")]
    assert blocks == expected_blocks, "a body of the book was lost or reordered"


def test_fb2_rejects_entity_declarations() -> None:
    data = (
        b'<!DOCTYPE FictionBook [<!ENTITY x "expanded">]>'
        b"<FictionBook><body><section><p>&x;</p></section></body></FictionBook>"
    )
    with pytest.raises(DocumentRejectedError) as caught:
        _blocks(data)
    expected_message = "XML содержит запрещённые конструкции"
    assert str(caught.value) == expected_message, "FB2 entities were not rejected"


def test_fb2_extracts_text_from_nesting_deeper_than_the_recursion_limit() -> None:
    depth = 5000
    data = (
        b"<FictionBook><body>"
        + b"<section>" * depth
        + "<p>Глава в глубине</p>".encode()
        + b"</section>" * depth
        + b"</body></FictionBook>"
    )
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Paragraph("Глава в глубине")]
    assert blocks == expected_blocks, "deeply nested FB2 text was not extracted"


def test_fb2_keeps_loose_text_and_tails_in_document_order() -> None:
    data = (
        "<FictionBook><body><section>Вступление<p>Первый</p>хвост"
        "<section><p>Второй</p></section>финал</section></body></FictionBook>"
    ).encode()
    blocks = _blocks(data)
    expected_blocks: list[Block] = [
        Paragraph(text) for text in ("Вступление", "Первый", "хвост", "Второй", "финал")
    ]
    assert blocks == expected_blocks, "FB2 loose text or tails were reordered"


def test_fb2_skips_blocks_without_text() -> None:
    data = "<FictionBook><body><p>   </p><p>Эпилог</p></body></FictionBook>".encode()
    blocks = _blocks(data)
    expected_blocks: list[Block] = [Paragraph("Эпилог")]
    assert blocks == expected_blocks, "an empty FB2 block added a block"
