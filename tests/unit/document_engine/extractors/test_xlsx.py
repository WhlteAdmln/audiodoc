# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors xlsx."""

from pathlib import Path

import pytest
from defusedxml.common import EntitiesForbidden

import audiodoc.document_engine.extractors.xlsx as xlsx_module
from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Omission,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.xlsx import extract_xlsx
from audiodoc.document_engine.text_budget import StopReason
from tests.support.document_engine.builders import create_xlsx
from tests.support.document_engine.hostile_documents import with_external_entity
from tests.support.document_engine.openpyxl_workbooks import FakeSheet, FakeWorkbook


def _blocks(data: bytes) -> list[Block]:
    return list(extract_xlsx(data, DocumentContext(Deadline(10), "umsatz.xlsx")))


@pytest.fixture(name="capped_workbook")
def fixture_capped_workbook(monkeypatch: pytest.MonkeyPatch) -> FakeWorkbook:
    """Serve a three-row workbook to the extractor with two-row and column caps."""
    sheet = FakeSheet(
        "Capped", [("one", "two"), ("three", "four"), ("must not be read",)]
    )
    workbook = FakeWorkbook([sheet])
    monkeypatch.setattr(xlsx_module, "MAX_SHEET_ROWS", 2)
    monkeypatch.setattr(xlsx_module, "MAX_SHEET_COLUMNS", 2)
    monkeypatch.setattr(
        xlsx_module, "load_workbook", lambda *_args, **_kwargs: workbook
    )
    return workbook


def test_xlsx_reads_one_row_and_column_past_the_caps(
    capped_workbook: FakeWorkbook,
) -> None:
    _blocks(b"workbook")

    sheet = capped_workbook.worksheets[0]
    expected_arguments = {
        "max_row": 3,
        "max_col": 3,
        "values_only": True,
        "closed": True,
    }
    actual_arguments = {**sheet.read_arguments, "closed": capped_workbook.closed}
    assert actual_arguments == expected_arguments, (
        "one row and column past the caps must be read and the workbook closed"
    )


@pytest.mark.usefixtures("capped_workbook")
@pytest.mark.parametrize(
    ("row", "expected_count"),
    [(("one", "two"), 1), (("three", "four"), 1), (("must not be read",), 0)],
)
def test_xlsx_extracts_only_rows_within_caps(
    row: tuple[str, ...], expected_count: int
) -> None:
    rows = next(
        block.rows for block in _blocks(b"workbook") if isinstance(block, Table)
    )

    assert rows.count(row) == expected_count, (
        "only rows within the caps must be extracted"
    )


@pytest.mark.usefixtures("capped_workbook")
def test_xlsx_yields_the_row_limit_after_the_table_of_a_cut_sheet() -> None:
    blocks = _blocks(b"workbook")

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Capped"),
        Table((("one", "two"), ("three", "four"))),
        Omission(StopReason.ROW_LIMIT),
    ]
    assert blocks == expected_blocks, "the row cut was not reported after the table"


@pytest.fixture(name="wide_workbook")
def fixture_wide_workbook(monkeypatch: pytest.MonkeyPatch) -> FakeWorkbook:
    """Serve a sheet with a cell past a two-column cap and a second sheet."""
    wide = FakeSheet("Wide", [("Kd", 41, "past the cap")])
    second = FakeSheet("Zweites", [("Ω-3",)])
    workbook = FakeWorkbook([wide, second])
    monkeypatch.setattr(xlsx_module, "MAX_SHEET_COLUMNS", 2)
    monkeypatch.setattr(
        xlsx_module, "load_workbook", lambda *_args, **_kwargs: workbook
    )
    return workbook


@pytest.mark.usefixtures("wide_workbook")
def test_xlsx_yields_the_column_limit_after_the_table_of_a_cut_sheet() -> None:
    blocks = _blocks(b"workbook")

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Wide"),
        Table((("Kd", "41"),)),
        Omission(StopReason.COLUMN_LIMIT),
    ]
    assert blocks[:3] == expected_blocks, "the column cut was not reported"


@pytest.mark.usefixtures("wide_workbook")
def test_xlsx_reads_the_next_sheet_after_a_cut_sheet() -> None:
    blocks = _blocks(b"workbook")

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Zweites"),
        Table((("Ω-3",),)),
    ]
    assert blocks[3:] == expected_blocks, "a cut sheet stopped the extraction"


@pytest.fixture(name="gapped_workbook")
def fixture_gapped_workbook(monkeypatch: pytest.MonkeyPatch) -> FakeWorkbook:
    """Serve a sheet whose row has an inner and trailing empty cells."""
    sheet = FakeSheet("Gaps", [("Kp", None, 7, "", None, None)])
    workbook = FakeWorkbook([sheet])
    monkeypatch.setattr(
        xlsx_module, "load_workbook", lambda *_args, **_kwargs: workbook
    )
    return workbook


@pytest.mark.usefixtures("gapped_workbook")
def test_xlsx_ends_row_at_last_non_empty_cell() -> None:
    blocks = _blocks(b"workbook")

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Gaps"),
        Table((("Kp", "", "7"),)),
    ]
    assert blocks == expected_blocks, (
        "a row must keep inner gaps and end at its last cell"
    )


def test_xlsx_strips_the_text_of_each_cell(monkeypatch: pytest.MonkeyPatch) -> None:
    sheet = FakeSheet("Ränder", [(" ", "  Brutto ", "19 %\t", "   ")])
    workbook = FakeWorkbook([sheet])
    monkeypatch.setattr(
        xlsx_module, "load_workbook", lambda *_args, **_kwargs: workbook
    )

    blocks = _blocks(b"workbook")

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Ränder"),
        Table((("", "Brutto", "19 %"),)),
    ]
    assert blocks == expected_blocks, "the cells kept the spaces around their text"


def test_xlsx_skips_a_row_without_text(monkeypatch: pytest.MonkeyPatch) -> None:
    sheet = FakeSheet("Lücken", [("Σ",), (None, "  "), ("ü", None)])
    workbook = FakeWorkbook([sheet])
    monkeypatch.setattr(
        xlsx_module, "load_workbook", lambda *_args, **_kwargs: workbook
    )

    blocks = _blocks(b"workbook")

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Lücken"),
        Table((("Σ",), ("ü",))),
    ]
    assert blocks == expected_blocks, "a row without text became a table row"


def test_xlsx_closes_the_workbook_when_the_reader_stops_early(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workbook = FakeWorkbook([FakeSheet("Erstes", [("q",)]), FakeSheet("Zwei", [])])
    monkeypatch.setattr(
        xlsx_module, "load_workbook", lambda *_args, **_kwargs: workbook
    )
    blocks = extract_xlsx(b"workbook", DocumentContext(Deadline(10), "kurz.xlsx"))
    next(blocks)

    blocks.close()

    assert workbook.closed is True, "the workbook stayed open after an early stop"


def test_xlsx_extracts_workbook_rows_without_padding() -> None:
    blocks = _blocks(create_xlsx())

    expected_blocks: list[Block] = [
        Section(SectionKind.SHEET, "Test sheet"),
        Table((("Name", "Value"), ("Document engine", "Works!"))),
    ]
    assert blocks == expected_blocks, "rows of a real workbook must not be padded"


@pytest.mark.parametrize(
    "expected_block",
    [
        Section(SectionKind.SHEET, "Test sheet"),
        Table((("Name", "Value"), ("Document engine", "Works!"))),
    ],
)
def test_xlsx_extracts_sheet_name_and_rows(expected_block: Block) -> None:
    blocks = _blocks(create_xlsx())

    assert expected_block in blocks, "the sheet section and rows must be extracted"


def test_xlsx_rejects_a_worksheet_with_an_external_entity(tmp_path: Path) -> None:
    secret = tmp_path / "ledger.csv"
    secret.write_text("IBAN DE44 5001", encoding="utf-8")
    data = with_external_entity(
        create_xlsx(), "xl/worksheets/sheet1.xml", "Document engine", secret
    )

    with pytest.raises(ValueError, match="Unable to read workbook") as caught:
        _blocks(data)

    assert isinstance(caught.value.__cause__, EntitiesForbidden), (
        "the worksheet entity was not refused by defusedxml"
    )
