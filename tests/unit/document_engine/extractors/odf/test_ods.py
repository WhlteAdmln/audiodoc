# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf ods."""

import pytest

import audiodoc.document_engine.extractors.odf.ods as ods_module
from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Omission,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.document_engine.extractors.odf.ods import extract_ods
from audiodoc.document_engine.text_budget import StopReason
from tests.support.document_engine.builders import (
    create_merged_ods,
    create_ods,
    create_repeated_ods,
)
from tests.support.document_engine.odf_documents import load_document


def _blocks(data: bytes) -> list[Block]:
    return list(extract_odf(data, "ods", DocumentContext(Deadline(10), "tabelle.ods")))


def test_ods_stops_at_configured_row_and_column_caps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ods_module, "MAX_SHEET_ROWS", 1)
    monkeypatch.setattr(ods_module, "MAX_SHEET_COLUMNS", 1)

    blocks = _blocks(create_ods())

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Test sheet"),
        Table((("Name",),)),
        Omission(StopReason.COLUMN_LIMIT),
        Omission(StopReason.ROW_LIMIT),
    ]
    assert blocks == expected_blocks, "the row and column caps were not applied"


@pytest.mark.parametrize(
    ("cap_name", "expected_reason"),
    [
        ("MAX_SHEET_ROWS", StopReason.ROW_LIMIT),
        ("MAX_SHEET_COLUMNS", StopReason.COLUMN_LIMIT),
    ],
)
def test_ods_reports_the_limit_that_cut_the_sheet(
    monkeypatch: pytest.MonkeyPatch, cap_name: str, expected_reason: StopReason
) -> None:
    monkeypatch.setattr(ods_module, cap_name, 1)

    blocks = _blocks(create_ods())

    assert blocks[-1] == Omission(expected_reason), "the sheet cut was missed"


@pytest.mark.parametrize(
    ("row", "expected_cut"),
    [(("Kód", "", "x9"), True), (("Kód", ""), False)],
)
def test_ods_reports_only_text_past_the_column_cap(
    monkeypatch: pytest.MonkeyPatch,
    row: tuple[str, ...],
    *,
    expected_cut: bool,
) -> None:
    monkeypatch.setattr(ods_module, "MAX_SHEET_COLUMNS", 1)

    blocks = _blocks(create_ods((row,)))

    cut = Omission(StopReason.COLUMN_LIMIT) in blocks
    assert cut is expected_cut, "wrong column cut report"


def test_ods_yields_no_table_for_a_sheet_without_text() -> None:
    blocks = _blocks(create_ods((("", ""), ("",))))

    expected_blocks: list[Block] = [Section(SectionKind.SHEET, "Test sheet")]
    assert blocks == expected_blocks, "a sheet without text yielded a table"


def test_ods_extracts_sheet_names_and_rows() -> None:
    blocks = _blocks(create_ods())

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Test sheet"),
        Table((("Name", "Value"), ("Document engine", "Works!"))),
    ]
    assert blocks == expected_blocks, "wrong sheet blocks from the ODF dispatcher"


def test_ods_extracts_sheet_names_and_rows_from_loaded_document() -> None:
    document = load_document(create_ods())

    blocks = list(extract_ods(document, Deadline(10)))

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Test sheet"),
        Table((("Name", "Value"), ("Document engine", "Works!"))),
    ]
    assert blocks == expected_blocks, "wrong sheet blocks from a loaded document"


def test_ods_expands_repeated_rows_and_cells() -> None:
    data = create_repeated_ods(
        ((3, (("x", 1), ("1", 1))), (1, (("A", 1), ("z", 2), ("B", 1))))
    )

    blocks = _blocks(data)

    expected_rows = (("x", "1"), ("x", "1"), ("x", "1"), ("A", "z", "z", "B"))
    assert blocks[1] == Table(expected_rows), "repeated rows or cells were not expanded"


def test_ods_keeps_the_position_of_cells_after_a_repeated_gap() -> None:
    data = create_repeated_ods(((1, (("m4", 1), ("", 2), ("k", 1))),))

    blocks = _blocks(data)

    expected_rows = (("m4", "", "", "k"),)
    assert blocks[1] == Table(expected_rows), "an empty repeated gap shifted a cell"


def test_ods_drops_empty_rows_and_trailing_empty_cells() -> None:
    data = create_ods((("a", "b"), ("", ""), ("c", "")))

    blocks = _blocks(data)

    expected_rows = (("a", "b"), ("c",))
    assert blocks[1] == Table(expected_rows), "an empty row or trailing cell was kept"


def test_ods_cuts_a_repeated_row_at_the_row_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ods_module, "MAX_SHEET_ROWS", 2)
    data = create_repeated_ods(((3, (("q7", 1),)),))

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Test sheet"),
        Table((("q7",), ("q7",))),
        Omission(StopReason.ROW_LIMIT),
    ]
    assert blocks == expected_blocks, "the row cap was missed"


def test_ods_cuts_a_repeated_cell_at_the_column_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ods_module, "MAX_SHEET_COLUMNS", 2)
    data = create_repeated_ods(((1, (("w", 3),)),))

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Test sheet"),
        Table((("w", "w"),)),
        Omission(StopReason.COLUMN_LIMIT),
    ]
    assert blocks == expected_blocks, "the column cap was missed"


def test_ods_ignores_huge_empty_padding_without_truncation() -> None:
    data = create_repeated_ods(
        ((1, (("Dauer", 1),)), (2_000_000_000, (("", 2_000_000_000),)))
    )

    blocks = list(extract_odf(data, "ods", DocumentContext(Deadline(5), "leer.ods")))

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Test sheet"),
        Table((("Dauer",),)),
    ]
    assert blocks == expected_blocks, "empty padding was not free"


def test_ods_keeps_the_column_of_cells_after_a_merged_cell() -> None:
    data = create_merged_ods(
        (
            (("Name", 2, False), ("", 1, True), ("Value", 1, False)),
            (("a", 1, False), ("b", 1, False), ("c", 1, False)),
        )
    )

    blocks = _blocks(data)

    expected_rows = (("Name", "", "Value"), ("a", "b", "c"))
    assert blocks[1] == Table(expected_rows), "a covered cell shifted the next cell"


def test_ods_expands_repeated_covered_cells() -> None:
    data = create_merged_ods(((("Region", 4, False), ("", 3, True), ("Σ", 1, False)),))

    blocks = _blocks(data)

    expected_rows = (("Region", "", "", "", "Σ"),)
    assert blocks[1] == Table(expected_rows), "repeated covered cells were not expanded"


def test_ods_drops_the_hidden_text_of_a_covered_cell() -> None:
    data = create_merged_ods(
        ((("Q3", 2, False), ("skryto", 1, True), ("88", 1, False)),)
    )

    blocks = _blocks(data)

    expected_rows = (("Q3", "", "88"),)
    assert blocks[1] == Table(expected_rows), "the hidden text of a covered cell leaked"


def test_ods_ignores_huge_covered_padding_without_truncation() -> None:
    data = create_merged_ods(((("Gesamt", 1, False), ("", 2_000_000_000, True)),))

    blocks = list(extract_odf(data, "ods", DocumentContext(Deadline(7), "breit.ods")))

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Test sheet"),
        Table((("Gesamt",),)),
    ]
    assert blocks == expected_blocks, "covered padding was not free"
