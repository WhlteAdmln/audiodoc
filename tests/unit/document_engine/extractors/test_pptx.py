# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors pptx."""

from io import BytesIO
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.pptx import extract_pptx
from audiodoc.document_engine.pipeline import process_document_sync
from audiodoc.document_engine.text_budget import TextBudget
from tests.support.document_engine.builders import create_pptx
from tests.support.document_engine.hostile_documents import with_external_entity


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

    text = extract_pptx(output.getvalue())

    expected_text = "--- Слайд 1 ---\nOst | 9c"
    assert text == expected_text, "an empty table row became a separator line"


def test_pptx_extracts_text_inside_nested_group_shapes() -> None:
    text = extract_pptx(_build_grouped_pptx())

    expected_text = "--- Слайд 1 ---\nВложенная подпись 4b"
    assert text == expected_text, "the text of a grouped shape was lost"


def test_pptx_extracts_table_rows() -> None:
    data = _build_table_pptx()

    text = process_document_sync(data, "table.pptx")["text"]

    table_row = "Name | Value"
    assert table_row in text, "the table row was not extracted"


def test_pptx_truncates_table_text() -> None:
    data = _build_table_pptx()
    budget = TextBudget(20)
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    extract_pptx(data, context=context)

    assert budget.truncated is True, "table text over the budget was not truncated"


def test_pptx_extracts_slide_heading_and_text() -> None:
    text = extract_pptx(create_pptx())

    expected_text = "--- Слайд 1 ---\nPPTX test\nDocument engine works!"
    assert text == expected_text, "the slide heading or text was not extracted"


def test_pptx_cuts_the_slide_label_at_the_budget() -> None:
    presentation = Presentation()
    presentation.slides.add_slide(presentation.slide_layouts[6])
    presentation.slides.add_slide(presentation.slide_layouts[6])
    output = BytesIO()
    presentation.save(output)
    budget = TextBudget(5)
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_pptx(output.getvalue(), context=context)

    expected = ("--- С", True)
    actual = (text, budget.truncated)
    assert actual == expected, "the slide label was not cut at the budget"


def test_pptx_keeps_external_entity_content_out_of_the_text(tmp_path: Path) -> None:
    secret = tmp_path / "token.txt"
    secret.write_text("ghp_Zq81 токен", encoding="utf-8")
    data = with_external_entity(
        create_pptx(), "ppt/slides/slide1.xml", "Document engine works!", secret
    )

    text = extract_pptx(data)

    expected = "--- Слайд 1 ---\nPPTX test"
    assert text == expected, "an external entity was resolved into the slide text"
