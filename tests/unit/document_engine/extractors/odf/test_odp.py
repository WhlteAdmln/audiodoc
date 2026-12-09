# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf odp."""

from io import BytesIO

import pytest
from odf.draw import Page
from odf.opendocument import OpenDocument
from odf.opendocument import load as load_odf
from odf.text import H

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Heading,
    ListBlock,
    ListItem,
    Note,
    Paragraph,
    Section,
    SectionKind,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.document_engine.extractors.odf.odp import extract_odp
from tests.support.document_engine.builders import (
    create_odp,
    create_odp_blocks,
    create_odp_content,
)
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


def test_odp_yields_a_title_frame_as_a_second_level_heading() -> None:
    pages = (
        '<draw:page><draw:frame presentation:class="title"><draw:text-box>'
        "<text:p>Quartalszahlen Q2</text:p></draw:text-box></draw:frame></draw:page>"
    )

    blocks = _blocks(create_odp_content(pages))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Heading(2, "Quartalszahlen Q2"),
    ]
    assert blocks == expected_blocks, "a title frame did not become a heading"


def test_odp_joins_the_lines_of_a_title_frame_with_spaces() -> None:
    pages = (
        '<draw:page><draw:frame presentation:class="title"><draw:text-box>'
        "<text:p>Plan<text:line-break/>für 2027</text:p><text:p>und danach</text:p>"
        "</draw:text-box></draw:frame></draw:page>"
    )

    blocks = _blocks(create_odp_content(pages))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Heading(2, "Plan für 2027 und danach"),
    ]
    assert blocks == expected_blocks, "the lines of a title frame were not joined"


def test_odp_skips_a_title_frame_without_text() -> None:
    pages = (
        '<draw:page><draw:frame presentation:class="title"><draw:text-box>'
        "<text:p>  </text:p></draw:text-box></draw:frame></draw:page>"
    )

    blocks = _blocks(create_odp_content(pages))

    expected_blocks: list[Block] = [Section(SectionKind.SLIDE, "1")]
    assert blocks == expected_blocks, "a title frame without text became a heading"


def test_odp_yields_an_outline_frame_as_a_nested_list() -> None:
    pages = (
        '<draw:page><draw:frame presentation:class="outline"><draw:text-box>'
        "<text:list><text:list-item><text:p>Umsatz</text:p><text:list>"
        "<text:list-item><text:p>Inland 61 %</text:p></text:list-item></text:list>"
        "</text:list-item></text:list></draw:text-box></draw:frame></draw:page>"
    )

    blocks = _blocks(create_odp_content(pages))

    nested = ListBlock((ListItem("Inland 61 %"),), ordered=False)
    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        ListBlock((ListItem("Umsatz", (nested,)),), ordered=False),
    ]
    assert blocks == expected_blocks, "an outline frame did not become a nested list"


def test_odp_numbers_an_outline_list_with_a_number_style() -> None:
    styles = (
        '<text:list-style style:name="P5"><text:list-level-style-number'
        ' text:level="1" style:num-format="1"/></text:list-style>'
    )
    pages = (
        '<draw:page><draw:frame presentation:class="outline"><draw:text-box>'
        '<text:list text:style-name="P5"><text:list-item><text:p>Einleitung'
        "</text:p></text:list-item></text:list></draw:text-box></draw:frame>"
        "</draw:page>"
    )

    blocks = _blocks(create_odp_content(pages, styles))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        ListBlock((ListItem("Einleitung"),), ordered=True),
    ]
    assert blocks == expected_blocks, "an outline list with a number style was bulleted"


def test_odp_keeps_a_paragraph_of_an_outline_frame_outside_a_list() -> None:
    pages = (
        '<draw:page><draw:frame presentation:class="outline"><draw:text-box>'
        "<text:p>Lose Zeile 4</text:p></draw:text-box></draw:frame></draw:page>"
    )

    blocks = _blocks(create_odp_content(pages))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("Lose Zeile 4"),
    ]
    assert blocks == expected_blocks, "a paragraph outside a list was lost"


def test_odp_keeps_the_paragraphs_of_a_frame_of_another_class() -> None:
    pages = (
        '<draw:page><draw:frame presentation:class="subtitle"><draw:text-box>'
        "<text:p>Vertraulich</text:p><text:p>Stand 03.11.</text:p></draw:text-box>"
        "</draw:frame></draw:page>"
    )

    blocks = _blocks(create_odp_content(pages))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("Vertraulich"),
        Paragraph("Stand 03.11."),
    ]
    assert blocks == expected_blocks, "a frame of another class lost its paragraphs"


def test_odp_yields_the_speaker_notes_as_a_note() -> None:
    pages = (
        "<draw:page><draw:frame><draw:text-box><text:p>Folientext</text:p>"
        "</draw:text-box></draw:frame><presentation:notes><draw:page-thumbnail/>"
        '<draw:frame presentation:class="notes"><draw:text-box><text:p>Langsam'
        " sprechen</text:p><text:p>Demo zeigen</text:p></draw:text-box></draw:frame>"
        "</presentation:notes></draw:page>"
    )

    blocks = _blocks(create_odp_content(pages))

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("Folientext"),
        Note("Langsam sprechen\nDemo zeigen"),
    ]
    assert blocks == expected_blocks, "the speaker notes did not become a note"


def test_odp_skips_speaker_notes_without_text() -> None:
    pages = (
        "<draw:page><presentation:notes><draw:page-thumbnail/><draw:frame"
        ' presentation:class="notes"><draw:text-box><text:p> </text:p>'
        "</draw:text-box></draw:frame></presentation:notes></draw:page>"
    )

    blocks = _blocks(create_odp_content(pages))

    expected_blocks: list[Block] = [Section(SectionKind.SLIDE, "1")]
    assert blocks == expected_blocks, "speaker notes without text became a note"
