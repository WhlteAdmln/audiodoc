# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors docx."""

import re
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph, Table
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.docx import extract_docx
from audiodoc.document_engine.limits import MAX_TABLE_ROW_CELLS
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


def _blocks(data: bytes) -> list[Block]:
    return list(extract_docx(data, DocumentContext(Deadline(10), "bericht.docx")))


def test_docx_extracts_paragraphs_and_table_cells() -> None:
    blocks = _blocks(create_docx())

    expected_blocks: list[Block] = [
        Paragraph("DOCX test"),
        Paragraph("Document engine works!"),
        Table((("Name", "Value"),)),
    ]
    assert blocks == expected_blocks, "paragraphs or table cells were not extracted"


def test_docx_yields_a_paragraph_for_each_body_paragraph() -> None:
    document = Document()
    document.add_paragraph("Ёлка №3")
    document.add_paragraph("Zweite Zeile")
    output = BytesIO()
    document.save(output)

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [Paragraph("Ёлка №3"), Paragraph("Zweite Zeile")]
    assert blocks == expected_blocks, "the body paragraphs were not kept apart"


def test_docx_skips_a_paragraph_without_text() -> None:
    document = Document()
    document.add_paragraph("   ")
    document.add_paragraph("Fin. ½")
    output = BytesIO()
    document.save(output)

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [Paragraph("Fin. ½")]
    assert blocks == expected_blocks, "a paragraph without text became a block"


def test_docx_yields_a_table_for_each_table() -> None:
    document = Document()
    document.add_paragraph("")
    empty_table = document.add_table(rows=1, cols=1)
    empty_table.cell(0, 0).text = ""
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Σίσυφος-42"
    output = BytesIO()
    document.save(output)

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [Table((("",),)), Table((("Σίσυφος-42",),))]
    assert blocks == expected_blocks, "a table was lost or merged with another one"


def test_docx_rejects_a_table_row_wider_than_the_limit() -> None:
    data = _docx_with_spanned_cell(2_000_000_000, "Überspannt")

    with pytest.raises(DocumentRejectedError) as error:
        _blocks(data)

    message = str(error.value)
    expected_message = "Строка таблицы DOCX слишком широкая"
    assert message == expected_message, "a table cell with a huge span must be rejected"


def test_docx_repeats_a_spanned_cell_up_to_the_row_limit() -> None:
    data = _docx_with_spanned_cell(MAX_TABLE_ROW_CELLS, "q7")

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Table((("q7",) * MAX_TABLE_ROW_CELLS,))]
    assert blocks == expected_blocks, "a row at the width limit was not extracted"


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

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [
        Table((("Север", "a1"), ("Север", "b2"), ("Юг", "c3")))
    ]
    assert blocks == expected_blocks, "a vertically merged cell was not repeated"


def test_docx_repeats_a_merged_block_in_each_grid_cell_it_covers() -> None:
    document = Document()
    table = document.add_table(rows=2, cols=3)
    table.cell(0, 0).merge(table.cell(1, 1)).text = "Блок-7"
    table.cell(0, 2).text = "r0"
    table.cell(1, 2).text = "r1"
    output = BytesIO()
    document.save(output)

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [
        Table((("Блок-7", "Блок-7", "r0"), ("Блок-7", "Блок-7", "r1")))
    ]
    assert blocks == expected_blocks, "a merged block was not repeated in every cell"


def test_docx_extracts_a_tall_vertically_merged_table_before_the_deadline() -> None:
    row_count = 200
    texts = tuple(f"s{column * 7 % 13}" for column in range(64))
    data = _docx_with_merged_rows(list(texts), row_count)

    blocks = list(extract_docx(data, DocumentContext(Deadline(5), "hoch.docx")))

    expected_blocks: list[Block] = [Table((texts,) * row_count)]
    assert blocks == expected_blocks, "a tall vertically merged table was not extracted"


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
        _blocks(data)

    message = str(error.value)
    expected_message = "no cell above the merged cell at grid offset 0"
    assert message == expected_message, "an orphan merge continuation was not reported"


def test_docx_yields_the_rows_of_a_table_in_one_block() -> None:
    document = Document()
    table = document.add_table(rows=2, cols=1)
    table.cell(0, 0).text = "Zeile 1"
    table.cell(1, 0).text = "Zeile 2"
    output = BytesIO()
    document.save(output)

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [Table((("Zeile 1",), ("Zeile 2",)))]
    assert blocks == expected_blocks, "the rows of a table were split into blocks"


def test_docx_keeps_external_entity_content_out_of_the_text(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("Пароль-8812", encoding="utf-8")
    data = with_external_entity(
        create_docx(), "word/document.xml", "Document engine works!", secret
    )

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        Paragraph("DOCX test"),
        Table((("Name", "Value"),)),
    ]
    assert blocks == expected_blocks, "an external entity was resolved into the text"


def test_docx_keeps_a_table_between_the_paragraphs_around_it() -> None:
    document = Document()
    document.add_paragraph("Перед таблицей")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Q1"
    table.cell(0, 1).text = "7,5 %"
    document.add_paragraph("After the table")
    output = BytesIO()
    document.save(output)

    blocks = _blocks(output.getvalue())

    expected_blocks: list[Block] = [
        Paragraph("Перед таблицей"),
        Table((("Q1", "7,5 %"),)),
        Paragraph("After the table"),
    ]
    assert blocks == expected_blocks, "the DOCX table did not keep the body order"
