# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors pptx."""

from io import BytesIO
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Paragraph,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.pptx import extract_pptx
from tests.support.document_engine.builders import create_pptx
from tests.support.document_engine.hostile_documents import with_external_entity


def _blocks(data: bytes) -> list[Block]:
    return list(extract_pptx(data, DocumentContext(Deadline(10), "vortrag.pptx")))


def _build_table_pptx() -> bytes:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    table = slide.shapes.add_table(1, 2, 0, 0, 3_000_000, 500_000).table
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Value"
    output = BytesIO()
    presentation.save(output)
    return output.getvalue()


def _build_grouped_pptx() -> bytes:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    outer = slide.shapes.add_group_shape()
    inner = outer.shapes.add_group_shape()
    box = inner.shapes.add_textbox(Emu(0), Emu(0), Emu(900_000), Emu(300_000))
    box.text_frame.text = "Вложенная подпись 4b"
    output = BytesIO()
    presentation.save(output)
    return output.getvalue()


def test_pptx_skips_a_table_row_of_empty_cells() -> None:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    table = slide.shapes.add_table(2, 2, 0, 0, 3_000_000, 500_000).table
    table.cell(0, 0).text = "Ost"
    table.cell(0, 1).text = "9c"
    output = BytesIO()
    presentation.save(output)

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Table((("Ost", "9c"),)),
    ]
    assert blocks == expected_blocks, "an empty table row became a table row"


def test_pptx_extracts_text_inside_nested_group_shapes() -> None:
    blocks = _blocks(_build_grouped_pptx())

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("Вложенная подпись 4b"),
    ]
    assert blocks == expected_blocks, "the text of a grouped shape was lost"


def test_pptx_extracts_table_rows() -> None:
    blocks = _blocks(_build_table_pptx())

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Table((("Name", "Value"),)),
    ]
    assert blocks == expected_blocks, "the table row was not extracted"


def test_pptx_yields_the_rows_of_a_table_in_one_block() -> None:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    table = slide.shapes.add_table(2, 1, 0, 0, 3_000_000, 500_000).table
    table.cell(0, 0).text = "Квартал"
    table.cell(1, 0).text = "Q4/26"
    output = BytesIO()
    presentation.save(output)

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Table((("Квартал",), ("Q4/26",))),
    ]
    assert blocks == expected_blocks, "the rows of a table were split into blocks"


def test_pptx_extracts_slide_heading_and_text() -> None:
    blocks = _blocks(create_pptx())

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("PPTX test"),
        Paragraph("Document engine works!"),
    ]
    assert blocks == expected_blocks, "the slide heading or text was not extracted"


def test_pptx_yields_a_section_for_each_slide() -> None:
    presentation = Presentation()
    presentation.slides.add_slide(presentation.slide_layouts[6])
    presentation.slides.add_slide(presentation.slide_layouts[6])
    output = BytesIO()
    presentation.save(output)

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Section(SectionKind.SLIDE, "2"),
    ]
    assert blocks == expected_blocks, "a slide without text lost its section"


def test_pptx_keeps_external_entity_content_out_of_the_text(tmp_path: Path) -> None:
    secret = tmp_path / "token.txt"
    secret.write_text("ghp_Zq81 токен", encoding="utf-8")
    data = with_external_entity(
        create_pptx(), "ppt/slides/slide1.xml", "Document engine works!", secret
    )

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        Section(SectionKind.SLIDE, "1"),
        Paragraph("PPTX test"),
    ]
    assert blocks == expected_blocks, "an external entity was resolved into the text"
