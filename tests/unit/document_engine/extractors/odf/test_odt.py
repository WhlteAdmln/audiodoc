# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf odt."""

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.document_engine.extractors.odf.odt import extract_odt
from tests.support.document_engine.builders import create_odt, create_odt_blocks
from tests.support.document_engine.odf_documents import load_document


def _blocks(data: bytes) -> list[Block]:
    return list(extract_odf(data, "odt", DocumentContext(Deadline(10), "brief.odt")))


def test_odt_extracts_headings_and_paragraphs() -> None:
    blocks = _blocks(create_odt())

    expected_blocks: list[Block] = [
        Paragraph("ODT test"),
        Paragraph("Document engine works!"),
    ]
    assert blocks == expected_blocks, "ODF dispatch lost headings or paragraphs"


def test_extract_odt_reads_a_loaded_document() -> None:
    document = load_document(create_odt())

    blocks = list(extract_odt(document, Deadline(10)))

    expected_blocks: list[Block] = [
        Paragraph("ODT test"),
        Paragraph("Document engine works!"),
    ]
    assert blocks == expected_blocks, "the ODT extractor lost headings or paragraphs"


def test_odt_skips_a_paragraph_without_text() -> None:
    blocks = (("p", "Anlage 1"), ("p", "   "), ("h", "Schluss"))

    extracted = _blocks(create_odt_blocks(blocks))

    expected_blocks: list[Block] = [Paragraph("Anlage 1"), Paragraph("Schluss")]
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
        Paragraph("Глава первая"),
        Paragraph("Утро в Твери."),
        Paragraph("Chapter 2"),
        Paragraph("Evening at Kirkwall."),
    ]
    assert extracted == expected_blocks, "the ODT headings lost the document order"


def test_odt_keeps_a_list_item_between_the_headings_around_it() -> None:
    blocks = (("h", "Zutaten"), ("li", "200 g Mehl"), ("h", "Zubereitung"))

    extracted = _blocks(create_odt_blocks(blocks))

    expected_blocks: list[Block] = [
        Paragraph("Zutaten"),
        Paragraph("200 g Mehl"),
        Paragraph("Zubereitung"),
    ]
    assert extracted == expected_blocks, "the ODT list item lost the document order"
