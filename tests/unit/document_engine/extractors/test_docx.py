# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors docx."""

import re
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from docx.document import Document as WordDocument
from docx.enum.style import WD_STYLE_TYPE

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Formula,
    Heading,
    ListBlock,
    ListItem,
    Paragraph,
    Table,
)
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.docx import extract_docx
from audiodoc.document_engine.limits import MAX_TABLE_ROW_CELLS
from tests.support.document_engine.builders import (
    create_docx,
    create_docx_body,
    create_docx_numbering,
    docx_numbered,
    docx_outlined,
)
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


def _docx_with_paragraph(content: str) -> bytes:
    document = Document()
    document.add_paragraph("slot-7")
    return _replace_in_document_part(
        _saved(document),
        b"<w:p><w:r><w:t>slot-7</w:t></w:r></w:p>",
        f"<w:p>{content}</w:p>".encode(),
    )


def _docx_with_cell(content: str) -> bytes:
    document = Document()
    document.add_table(rows=1, cols=1).cell(0, 0).text = "slot-9"
    return _replace_in_document_part(
        _saved(document),
        b"<w:p><w:r><w:t>slot-9</w:t></w:r></w:p>",
        f"<w:p>{content}</w:p>".encode(),
    )


def _saved(document: WordDocument) -> bytes:
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _blocks(data: bytes) -> list[Block]:
    return list(extract_docx(data, DocumentContext(Deadline(10), "bericht.docx")))


def test_docx_extracts_paragraphs_and_table_cells() -> None:
    blocks = _blocks(create_docx())

    expected_blocks: list[Block] = [
        Heading(1, "DOCX test"),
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
        Heading(1, "DOCX test"),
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


def test_docx_yields_a_heading_of_the_level_of_its_heading_style() -> None:
    document = Document()
    document.add_heading("Marktüberblick 2031", level=3)

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [Heading(3, "Marktüberblick 2031")]
    assert blocks == expected_blocks, "a heading style did not give its level"


def test_docx_yields_a_first_level_heading_for_the_title_style() -> None:
    document = Document()
    document.add_heading("Годовой отчёт", level=0)

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [Heading(1, "Годовой отчёт")]
    assert blocks == expected_blocks, "the title style did not give a first heading"


def test_docx_caps_a_heading_below_the_sixth_level() -> None:
    document = Document()
    document.add_heading("Anhang C.4", level=8)

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [Heading(6, "Anhang C.4")]
    assert blocks == expected_blocks, "a deep heading was not capped at level six"


def test_docx_yields_a_heading_for_a_style_based_on_a_heading_style() -> None:
    document = Document()
    style = document.styles.add_style("Kapitel Nord", WD_STYLE_TYPE.PARAGRAPH)
    style.base_style = document.styles["Heading 2"]
    document.add_paragraph("Fjorde und Inseln", style="Kapitel Nord")

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [Heading(2, "Fjorde und Inseln")]
    assert blocks == expected_blocks, "a style did not inherit the heading level"


def test_docx_yields_a_heading_for_the_outline_level_of_a_paragraph() -> None:
    data = create_docx_body((docx_outlined("Раздел 4", 1),), ())

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Heading(2, "Раздел 4")]
    assert blocks == expected_blocks, "a paragraph outline level did not give a heading"


def test_docx_keeps_a_paragraph_of_the_body_text_outline_level() -> None:
    data = create_docx_body((docx_outlined("Fließtext 9", 9),), ())

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Paragraph("Fließtext 9")]
    assert blocks == expected_blocks, "the body text outline level gave a heading"


def test_docx_reads_a_style_based_on_itself() -> None:
    document = Document()
    style = document.styles.add_style("Schleife", WD_STYLE_TYPE.PARAGRAPH)
    style.base_style = style
    document.add_paragraph("Kreislauf 8", style="Schleife")

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [Paragraph("Kreislauf 8")]
    assert blocks == expected_blocks, "a style based on itself was not read"


def test_docx_yields_a_bulleted_list_for_the_list_bullet_style() -> None:
    document = Document()
    document.add_paragraph("Äpfel", style="List Bullet")
    document.add_paragraph("Birnen ×3", style="List Bullet")

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Äpfel"), ListItem("Birnen ×3")), ordered=False)
    ]
    assert blocks == expected_blocks, "bulleted paragraphs did not become a list"


def test_docx_yields_an_ordered_list_for_the_list_number_style() -> None:
    document = Document()
    document.add_paragraph("Включить насос", style="List Number")
    document.add_paragraph("Open valve V-12", style="List Number")

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [
        ListBlock(
            (ListItem("Включить насос"), ListItem("Open valve V-12")), ordered=True
        )
    ]
    assert blocks == expected_blocks, "numbered paragraphs did not become a list"


def test_docx_numbers_a_list_by_a_style_based_on_a_list_style() -> None:
    document = Document()
    style = document.styles.add_style("Prüfschritt", WD_STYLE_TYPE.PARAGRAPH)
    style.base_style = document.styles["List Number"]
    document.add_paragraph("Sichtprüfung", style="Prüfschritt")

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Sichtprüfung"),), ordered=True)
    ]
    assert blocks == expected_blocks, "a style did not inherit the list numbering"


def test_docx_nests_a_list_item_under_the_item_of_the_level_above() -> None:
    paragraphs = (
        docx_numbered("Schritt 1", 0),
        docx_numbered("Detail a", 1),
        docx_numbered("Schritt 2", 0),
    )
    data = create_docx_body(paragraphs, ("decimal", "lowerLetter"))

    blocks = _blocks(data)

    nested = ListBlock((ListItem("Detail a"),), ordered=True)
    expected_blocks: list[Block] = [
        ListBlock(
            (ListItem("Schritt 1", (nested,)), ListItem("Schritt 2")), ordered=True
        )
    ]
    assert blocks == expected_blocks, "a list item was not nested by its level"


def test_docx_bullets_a_nested_level_with_the_bullet_format() -> None:
    paragraphs = (docx_numbered("Глава 1", 0), docx_numbered("пункт ✓", 1))
    data = create_docx_body(paragraphs, ("upperRoman", "bullet"))

    blocks = _blocks(data)

    nested = ListBlock((ListItem("пункт ✓"),), ordered=False)
    expected_blocks: list[Block] = [
        ListBlock((ListItem("Глава 1", (nested,)),), ordered=True)
    ]
    assert blocks == expected_blocks, "a bullet level did not keep its type"


def test_docx_bullets_a_level_without_a_number() -> None:
    data = create_docx_body((docx_numbered("Ohne Nummer", 0),), ("none",))

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Ohne Nummer"),), ordered=False)
    ]
    assert blocks == expected_blocks, "a level without a number became ordered"


def test_docx_keeps_a_list_item_above_the_first_level_at_the_top() -> None:
    paragraphs = (docx_numbered("tief 3", 2), docx_numbered("oben 1", 0))
    data = create_docx_body(paragraphs, ("decimal", "decimal", "decimal"))

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        ListBlock((ListItem("tief 3"), ListItem("oben 1")), ordered=True)
    ]
    assert blocks == expected_blocks, "a list did not start at its first item"


def test_docx_nests_a_level_above_the_ninth_like_the_ninth() -> None:
    paragraphs = (docx_numbered("neun", 8), docx_numbered("dreizehn", 12))
    data = create_docx_body(paragraphs, ("decimal",) * 13)

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        ListBlock((ListItem("neun"), ListItem("dreizehn")), ordered=True)
    ]
    assert blocks == expected_blocks, "a level above the ninth was not capped"


def test_docx_splits_a_list_where_the_type_of_its_level_changes() -> None:
    document = Document()
    document.add_paragraph("Milch", style="List Bullet")
    document.add_paragraph("Rühren", style="List Number")

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Milch"),), ordered=False),
        ListBlock((ListItem("Rühren"),), ordered=True),
    ]
    assert blocks == expected_blocks, "items of two types shared one list"


def test_docx_ends_a_list_at_the_paragraph_after_it() -> None:
    paragraphs = (
        docx_numbered("Erstens", 0),
        "<w:p><w:r><w:t>Zwischentext 5</w:t></w:r></w:p>",
        docx_numbered("Zweitens", 0),
    )
    data = create_docx_body(paragraphs, ("decimal",))

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Erstens"),), ordered=True),
        Paragraph("Zwischentext 5"),
        ListBlock((ListItem("Zweitens"),), ordered=True),
    ]
    assert blocks == expected_blocks, "a list did not end at the paragraph after it"


def test_docx_ends_a_list_at_the_table_after_it() -> None:
    document = Document()
    document.add_paragraph("Vorher", style="List Bullet")
    document.add_table(rows=1, cols=1).cell(0, 0).text = "Zelle 6"
    document.add_paragraph("Nachher", style="List Bullet")

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Vorher"),), ordered=False),
        Table((("Zelle 6",),)),
        ListBlock((ListItem("Nachher"),), ordered=False),
    ]
    assert blocks == expected_blocks, "a list did not end at the table after it"


def test_docx_keeps_a_list_across_an_empty_paragraph() -> None:
    paragraphs = (
        docx_numbered("Anfang", 0),
        "<w:p/>",
        docx_numbered("Zuletzt", 0),
    )
    data = create_docx_body(paragraphs, ("decimal",))

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Anfang"), ListItem("Zuletzt")), ordered=True)
    ]
    assert blocks == expected_blocks, "an empty paragraph split a list"


def test_docx_keeps_a_paragraph_of_list_zero_as_text() -> None:
    data = create_docx_body((docx_numbered("Nullliste", 0, "0"),), ("decimal",))

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Paragraph("Nullliste")]
    assert blocks == expected_blocks, "a paragraph with numbering removed became a list"


def test_docx_keeps_a_paragraph_of_an_undefined_list_as_text() -> None:
    data = create_docx_body((docx_numbered("Phantom 7", 0, "7"),), ("decimal",))

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Paragraph("Phantom 7")]
    assert blocks == expected_blocks, "a paragraph of an undefined list became a list"


def test_docx_keeps_a_paragraph_of_an_undefined_level_as_text() -> None:
    data = create_docx_body((docx_numbered("Ebene 4", 3),), ("decimal",))

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Paragraph("Ebene 4")]
    assert blocks == expected_blocks, "a paragraph of an undefined level became a list"


def test_docx_keeps_a_numbered_paragraph_without_a_numbering_part_as_text() -> None:
    data = create_docx_body((docx_numbered("Ohne Teil", 0),), ())

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Paragraph("Ohne Teil")]
    assert blocks == expected_blocks, "a paragraph without numbering became a list"


def test_docx_numbers_a_level_its_list_overrides() -> None:
    numbering = (
        '<w:abstractNum w:abstractNumId="2"><w:lvl w:ilvl="0">'
        '<w:numFmt w:val="bullet"/></w:lvl></w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="2"/><w:lvlOverride w:ilvl="0">'
        '<w:lvl w:ilvl="0"><w:numFmt w:val="decimal"/></w:lvl></w:lvlOverride>'
        "</w:num>"
    )
    data = create_docx_numbering((docx_numbered("Überschrieben 1", 0),), numbering)

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        ListBlock((ListItem("Überschrieben 1"),), ordered=True)
    ]
    assert blocks == expected_blocks, "a level override did not set the list type"


def test_docx_keeps_the_format_of_a_level_whose_override_only_restarts_it() -> None:
    numbering = (
        '<w:abstractNum w:abstractNumId="2"><w:lvl w:ilvl="0">'
        '<w:numFmt w:val="bullet"/></w:lvl></w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="2"/><w:lvlOverride w:ilvl="0">'
        '<w:startOverride w:val="4"/></w:lvlOverride></w:num>'
    )
    data = create_docx_numbering((docx_numbered("Neustart", 0),), numbering)

    blocks = _blocks(data)

    expected_blocks: list[Block] = [ListBlock((ListItem("Neustart"),), ordered=False)]
    assert blocks == expected_blocks, "a start override changed the list type"


def test_docx_reads_the_levels_of_a_list_linked_to_a_numbering_style() -> None:
    numbering = (
        '<w:abstractNum w:abstractNumId="5"><w:numStyleLink w:val="Gliederung"/>'
        '</w:abstractNum><w:abstractNum w:abstractNumId="6">'
        '<w:styleLink w:val="Gliederung"/><w:lvl w:ilvl="0">'
        '<w:numFmt w:val="decimal"/></w:lvl><w:lvl w:ilvl="1">'
        '<w:numFmt w:val="bullet"/></w:lvl></w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="5"/></w:num>'
        '<w:num w:numId="2"><w:abstractNumId w:val="6"/></w:num>'
    )
    styles = (
        '<w:style w:type="numbering" w:styleId="Gliederung">'
        '<w:name w:val="Gliederung"/><w:pPr><w:numPr><w:numId w:val="2"/>'
        "</w:numPr></w:pPr></w:style>"
    )
    paragraphs = (docx_numbered("Ziel", 0), docx_numbered("Teilziel 2b", 1))
    data = create_docx_numbering(paragraphs, numbering, styles)

    blocks = _blocks(data)

    nested = ListBlock((ListItem("Teilziel 2b"),), ordered=False)
    expected_blocks: list[Block] = [
        ListBlock((ListItem("Ziel", (nested,)),), ordered=True)
    ]
    assert blocks == expected_blocks, "a list linked to a numbering style was lost"


def test_docx_keeps_a_paragraph_of_a_list_linked_to_a_missing_style_as_text() -> None:
    numbering = (
        '<w:abstractNum w:abstractNumId="5"><w:numStyleLink w:val="Fehlt"/>'
        '</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="5"/></w:num>'
    )
    data = create_docx_numbering((docx_numbered("Verwaist", 0),), numbering)

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Paragraph("Verwaist")]
    assert blocks == expected_blocks, "a list linked to a missing style became a list"


def test_docx_keeps_a_paragraph_of_a_list_linked_to_itself_as_text() -> None:
    numbering = (
        '<w:abstractNum w:abstractNumId="5"><w:numStyleLink w:val="Kreis"/>'
        '</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="5"/></w:num>'
    )
    styles = (
        '<w:style w:type="numbering" w:styleId="Kreis"><w:name w:val="Kreis"/>'
        '<w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr></w:style>'
    )
    data = create_docx_numbering((docx_numbered("Ring 0", 0),), numbering, styles)

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Paragraph("Ring 0")]
    assert blocks == expected_blocks, "a list linked to itself became a list"


def test_docx_keeps_a_line_break_inside_a_paragraph() -> None:
    document = Document()
    paragraph = document.add_paragraph("Hafenstraße 12")
    paragraph.add_run().add_break()
    paragraph.add_run("20457 Hamburg")

    blocks = _blocks(_saved(document))

    expected_blocks: list[Block] = [Paragraph("Hafenstraße 12\n20457 Hamburg")]
    assert blocks == expected_blocks, "a line break inside a paragraph was lost"


def test_docx_keeps_an_inline_formula_inside_its_paragraph() -> None:
    data = _docx_with_paragraph(
        '<w:r><w:t xml:space="preserve">For </w:t></w:r>'
        "<m:oMath><m:r><m:t>m=1</m:t></m:r></m:oMath>"
        '<w:r><w:t xml:space="preserve">, the slit is narrow</w:t></w:r>'
    )

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Paragraph("For $m=1$, the slit is narrow")]
    assert blocks == expected_blocks, "an inline formula was dropped from its paragraph"


def test_docx_yields_a_display_formula_as_a_formula() -> None:
    data = _docx_with_paragraph(
        "<m:oMathPara><m:oMath><m:func><m:fName><m:r><m:t>sin</m:t></m:r></m:fName>"
        "<m:e><m:r><m:t>θ</m:t></m:r></m:e></m:func>"
        "<m:r><m:t>=mλ/a</m:t></m:r></m:oMath></m:oMathPara>"
    )

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Formula(r"\sin{θ}=mλ/a")]
    assert blocks == expected_blocks, "a display formula did not become a formula"


def test_docx_keeps_the_text_around_a_display_formula_in_order() -> None:
    data = _docx_with_paragraph(
        "<w:r><w:t>Dann gilt</w:t></w:r>"
        "<m:oMathPara><m:oMath><m:r><m:t>q=4</m:t></m:r></m:oMath></m:oMathPara>"
        "<w:r><w:t>und weiter</w:t></w:r>"
    )

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        Paragraph("Dann gilt"),
        Formula("q=4"),
        Paragraph("und weiter"),
    ]
    assert blocks == expected_blocks, "the text around a display formula lost its order"


def test_docx_yields_a_formula_for_each_line_of_a_display_formula() -> None:
    data = _docx_with_paragraph(
        "<m:oMathPara><m:oMath><m:r><m:t>a=1</m:t></m:r></m:oMath>"
        "<m:oMath><m:r><m:t>b=22</m:t></m:r></m:oMath></m:oMathPara>"
    )

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Formula("a=1"), Formula("b=22")]
    assert blocks == expected_blocks, "display formula lines were merged"


def test_docx_skips_an_empty_formula() -> None:
    data = _docx_with_paragraph("<m:oMathPara><m:oMath/></m:oMathPara><m:oMath/>")

    blocks = _blocks(data)

    expected_empty: list[Block] = []
    assert blocks == expected_empty, "an empty formula became a block"


def test_docx_keeps_an_inline_formula_in_a_table_cell() -> None:
    data = _docx_with_cell(
        '<w:r><w:t xml:space="preserve">Kraft </w:t></w:r>'
        "<m:oMath><m:r><m:t>F=ma</m:t></m:r></m:oMath>"
    )

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Table((("Kraft $F=ma$",),))]
    assert blocks == expected_blocks, "an inline formula was dropped from a table cell"


def test_docx_keeps_a_display_formula_in_a_table_cell_between_double_dollars() -> None:
    data = _docx_with_cell(
        "<m:oMathPara><m:oMath><m:r><m:t>v=s/t</m:t></m:r></m:oMath>"
        "<m:oMath><m:r><m:t>p=mv</m:t></m:r></m:oMath></m:oMathPara>"
    )

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Table((("$$v=s/t$$ $$p=mv$$",),))]
    assert blocks == expected_blocks, "a display formula was dropped from a table cell"
