# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf odp."""

from io import BytesIO

import pytest
from odf.draw import Page
from odf.opendocument import OpenDocument
from odf.opendocument import load as load_odf
from odf.text import H

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph, Section, SectionKind
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.document_engine.extractors.odf.odp import extract_odp
from tests.support.document_engine.builders import create_odp, create_odp_blocks
from tests.support.document_engine.odf_documents import load_document


def _blocks(data: bytes) -> list[Block]:
    return list(extract_odf(data, "odp", DocumentContext(Deadline(10), "folien.odp")))


@pytest.fixture(name="document_with_heading")
def fixture_document_with_heading() -> OpenDocument:
    """Return a presentation whose first slide has an added heading."""
    document = load_odf(BytesIO(create_odp()))
    page = document.getElementsByType(Page)[0]
    page.addElement(H(outlinelevel=1, text="ODP heading"), check_grammar=False)
    return document


def test_odp_extracts_an_added_heading(
    document_with_heading: OpenDocument,
) -> None:
    heading = Paragraph("ODP heading")
    blocks = list(extract_odp(document_with_heading, Deadline(10)))

    assert heading in blocks, "the heading is missing"


def test_odp_yields_an_added_heading_after_the_slide_text(
    document_with_heading: OpenDocument,
) -> None:
    blocks = list(extract_odp(document_with_heading, Deadline(10)))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("ODP test"),
        Paragraph("Document engine works!"),
        Paragraph("ODP heading"),
    ]
    assert blocks == expected_blocks, "the added heading lost its place on the slide"


def test_odp_skips_a_heading_without_text() -> None:
    document = load_odf(BytesIO(create_odp()))
    page = document.getElementsByType(Page)[0]
    page.addElement(H(outlinelevel=2, text="  "), check_grammar=False)

    blocks = list(extract_odp(document, Deadline(10)))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("ODP test"),
        Paragraph("Document engine works!"),
    ]
    assert blocks == expected_blocks, "a heading without text became a block"


def test_odp_extracts_slide_headings_and_paragraphs() -> None:
    blocks = _blocks(create_odp())

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("ODP test"),
        Paragraph("Document engine works!"),
    ]
    assert blocks == expected_blocks, "wrong slide blocks from the ODF dispatcher"


def test_odp_extracts_slide_headings_and_paragraphs_from_loaded_document() -> None:
    document = load_document(create_odp())

    blocks = list(extract_odp(document, Deadline(10)))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("ODP test"),
        Paragraph("Document engine works!"),
    ]
    assert blocks == expected_blocks, "wrong slide blocks from a loaded document"


def test_odp_keeps_slide_headings_and_paragraphs_in_document_order() -> None:
    blocks = (("h", "Quartal 3"), ("p", "Umsatz +12 %"), ("h", "Ausblick"))

    extracted = _blocks(create_odp_blocks(blocks))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("Quartal 3"),
        Paragraph("Umsatz +12 %"),
        Paragraph("Ausblick"),
    ]
    assert extracted == expected_blocks, "the slide text lost the document order"
