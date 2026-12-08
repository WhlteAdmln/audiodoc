# Copyright (c) 2026 Nikolai Zelensky
"""Unit tests for the FB2 extractor."""

import pytest

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.fb2 import extract_fb2
from tests.support.document_engine.builders import create_fb2


def _blocks(data: bytes) -> list[Block]:
    return list(extract_fb2(data, DocumentContext(Deadline(10), "skazka.fb2")))


def test_fb2_extracts_titles_paragraphs_and_nested_text() -> None:
    blocks = _blocks(create_fb2())

    expected_blocks: list[Block] = [
        Paragraph("FB2 test"),
        Paragraph("Document engine works!"),
        Paragraph("Text with emphasis preserved."),
    ]
    assert blocks == expected_blocks, "titles, paragraphs or nested text were lost"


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
