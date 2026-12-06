# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors docx."""

import re
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.docx import extract_docx
from audiodoc.document_engine.limits import MAX_TABLE_ROW_CELLS
from audiodoc.document_engine.text_budget import TextBudget
from tests.support.document_engine.builders import create_docx
from tests.support.document_engine.hostile_documents import with_external_entity


def _replace_in_document_part(docx: bytes, old: bytes, new: bytes) -> bytes:
    document_part = "word/document.xml"
    output = BytesIO()
    with (
        zipfile.ZipFile(BytesIO(docx)) as source,
        zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        for item in source.infolist():
            data = source.read(item)
            if item.filename == document_part:
                data = data.replace(old, new)
            target.writestr(item, data)
    return output.getvalue()


def _docx_with_merged_rows(texts: list[str], row_count: int) -> bytes:
    document = Document()
    table = document.add_table(rows=1, cols=len(texts))
    for column, text in enumerate(texts):
        table.cell(0, column).text = text
    saved = BytesIO()
    document.save(saved)
    with zipfile.ZipFile(BytesIO(saved.getvalue())) as source:
        part = source.read("word/document.xml")
    first_row = part[part.index(b"<w:tr>") : part.index(b"</w:tr>") + len(b"</w:tr>")]
    continuation = re.sub(
        rb"<w:p>.*?</w:p>",
        b"<w:p/>",
        first_row.replace(b"<w:tcPr>", b"<w:tcPr><w:vMerge/>"),
    )
    return _replace_in_document_part(
        saved.getvalue(),
        first_row,
        first_row + continuation * (row_count - 1),
    )


def _docx_with_spanned_cell(span: int, text: str) -> bytes:
    document = Document()
    table = document.add_table(rows=1, cols=2)
    merged = table.cell(0, 0).merge(table.cell(0, 1))
    merged.text = text
    saved = BytesIO()
    document.save(saved)
    return _replace_in_document_part(
        saved.getvalue(),
        b'<w:gridSpan w:val="2"/>',
        f'<w:gridSpan w:val="{span}"/>'.encode(),
    )


def test_docx_extracts_paragraphs_and_table_cells() -> None:
    text = extract_docx(create_docx())

    expected_text = "DOCX test\nDocument engine works!\nName | Value"
    assert text == expected_text, "paragraphs or table cells were not extracted"


def test_docx_marks_truncation_when_another_paragraph_follows_an_exact_fit() -> None:
    first_paragraph = "Ёлка №3"
    document = Document()
    document.add_paragraph(first_paragraph)
    document.add_paragraph("Zweite Zeile")
    output = BytesIO()
    document.save(output)

    budget = TextBudget(len(first_paragraph))
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_docx(output.getvalue(), context=context)

    expected = ("Ёлка №3", True)
    actual = (text, budget.truncated)
    assert actual == expected, (
        "an exact fit followed by more text must be marked as truncated"
    )


def test_docx_exact_fit_at_end_of_document_is_not_truncated() -> None:
    last_paragraph = "Fin. ½"
    document = Document()
    document.add_paragraph(last_paragraph)
    output = BytesIO()
    document.save(output)

    budget = TextBudget(len(last_paragraph))
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_docx(output.getvalue(), context=context)

    expected = ("Fin. ½", False)
    actual = (text, budget.truncated)
    assert actual == expected, (
        "an exact fit at the end of the document must not be truncated"
    )


def test_docx_skips_empty_content_and_truncates_table_rows() -> None:
    document = Document()
    document.add_paragraph("")
    empty_table = document.add_table(rows=1, cols=1)
    empty_table.cell(0, 0).text = ""
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Σίσυφος-42"
    output = BytesIO()
    document.save(output)

    budget = TextBudget(3)
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_docx(output.getvalue(), context=context)

    expected = ("Σίσ", True)
    actual = (text, budget.truncated)
    assert actual == expected, (
        "empty content was kept or the table row was not truncated"
    )


def test_docx_rejects_a_table_row_wider_than_the_limit() -> None:
    data = _docx_with_spanned_cell(2_000_000_000, "Überspannt")

    with pytest.raises(DocumentRejectedError) as error:
        extract_docx(data)

    message = str(error.value)
    expected_message = "Строка таблицы DOCX слишком широкая"
    assert message == expected_message, "a table cell with a huge span must be rejected"


def test_docx_repeats_a_spanned_cell_up_to_the_row_limit() -> None:
    data = _docx_with_spanned_cell(MAX_TABLE_ROW_CELLS, "q7")

    text = extract_docx(data)

    expected = " | ".join(["q7"] * MAX_TABLE_ROW_CELLS)
    assert text == expected, "a row at the width limit was not extracted"


def test_docx_repeats_a_vertically_merged_cell_in_each_row() -> None:
    document = Document()
    table = document.add_table(rows=3, cols=2)
    table.cell(0, 0).merge(table.cell(1, 0)).text = "Север"
    table.cell(0, 1).text = "a1"
    table.cell(1, 1).text = "b2"
    table.cell(2, 0).text = "Юг"
    table.cell(2, 1).text = "c3"
    output = BytesIO()
    document.save(output)

    text = extract_docx(output.getvalue())

    expected = "Север | a1\nСевер | b2\nЮг | c3"
    assert text == expected, "a vertically merged cell was not repeated in its rows"


def test_docx_repeats_a_merged_block_in_each_grid_cell_it_covers() -> None:
    document = Document()
    table = document.add_table(rows=2, cols=3)
    table.cell(0, 0).merge(table.cell(1, 1)).text = "Блок-7"
    table.cell(0, 2).text = "r0"
    table.cell(1, 2).text = "r1"
    output = BytesIO()
    document.save(output)

    text = extract_docx(output.getvalue())

    expected = "Блок-7 | Блок-7 | r0\nБлок-7 | Блок-7 | r1"
    assert text == expected, "a merged block was not repeated in every grid cell"


def test_docx_extracts_a_tall_vertically_merged_table_before_the_deadline() -> None:
    row_count = 200
    texts = [f"s{column * 7 % 13}" for column in range(64)]
    data = _docx_with_merged_rows(texts, row_count)
    context = ExtractContext(budget=TextBudget(10_000_000), deadline=Deadline(5))

    text = extract_docx(data, context=context)

    expected = "\n".join([" | ".join(texts)] * row_count)
    assert text == expected, "a tall vertically merged table was not extracted"


def test_docx_fails_on_a_merge_continuation_without_a_cell_above() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Waise"
    saved = BytesIO()
    document.save(saved)
    data = _replace_in_document_part(
        saved.getvalue(), b"<w:tcPr>", b"<w:tcPr><w:vMerge/>"
    )

    with pytest.raises(ValueError, match="no cell above") as error:
        extract_docx(data)

    message = str(error.value)
    expected_message = "no cell above the merged cell at grid offset 0"
    assert message == expected_message, "an orphan merge continuation was not reported"


def test_docx_stops_at_the_table_row_that_fills_the_budget() -> None:
    document = Document()
    table = document.add_table(rows=2, cols=1)
    table.cell(0, 0).text = "Zeile 1"
    table.cell(1, 0).text = "Zeile 2"
    output = BytesIO()
    document.save(output)
    budget = TextBudget(len("Zeile 1"))
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_docx(output.getvalue(), context=context)

    expected = ("Zeile 1", True)
    actual = (text, budget.truncated)
    assert actual == expected, (
        "the row after a full budget was read or not marked as truncated"
    )


def test_docx_keeps_external_entity_content_out_of_the_text(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("Пароль-8812", encoding="utf-8")
    data = with_external_entity(
        create_docx(), "word/document.xml", "Document engine works!", secret
    )

    text = extract_docx(data)

    expected = "DOCX test\nName | Value"
    assert text == expected, "an external entity was resolved into the text"


def test_docx_keeps_a_table_between_the_paragraphs_around_it() -> None:
    document = Document()
    document.add_paragraph("Перед таблицей")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Q1"
    table.cell(0, 1).text = "7,5 %"
    document.add_paragraph("After the table")
    output = BytesIO()
    document.save(output)

    text = extract_docx(output.getvalue())

    expected_text = "Перед таблицей\nQ1 | 7,5 %\nAfter the table"
    assert text == expected_text, "the DOCX table did not keep the body order"
