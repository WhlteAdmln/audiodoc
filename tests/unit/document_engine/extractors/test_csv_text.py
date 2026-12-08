# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors csv text."""

import csv

import pytest

from audiodoc.core import deadline as deadline_module
from audiodoc.core.deadline import Deadline, DeadlineExceededError
from audiodoc.document_engine.blocks import Block, Table
from audiodoc.document_engine.errors.documents import CsvFieldTooLargeError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.csv_text import extract_csv
from tests.support.core.clock import FakeMonotonicClock


def _blocks(data: bytes) -> list[Block]:
    return list(extract_csv(data, DocumentContext(Deadline(10), "tabelle.csv")))


@pytest.mark.parametrize(
    ("data", "expected_rows"),
    [
        (
            b"Name;Value\nDocument engine;Works!\n",
            (("Name", "Value"), ("Document engine", "Works!")),
        ),
        ("Имя\tВозраст\nАня\t30\n".encode(), (("Имя", "Возраст"), ("Аня", "30"))),
        (b"a|b\nc|d\n", (("a", "b"), ("c", "d"))),
    ],
    ids=["semicolon", "tab", "pipe"],
)
def test_detects_delimiter_and_splits_cells(
    data: bytes, expected_rows: tuple[tuple[str, ...], ...]
) -> None:
    blocks = _blocks(data)

    expected_blocks: list[Block] = [Table(expected_rows)]
    assert blocks == expected_blocks, "cells were not split on the detected delimiter"


def test_falls_back_to_the_excel_dialect_when_no_delimiter_is_found() -> None:
    blocks = _blocks("один\n".encode())

    expected_blocks: list[Block] = [Table((("один",),))]
    assert blocks == expected_blocks, "a single column was not read"


def test_keeps_a_single_column_that_a_letter_could_split() -> None:
    blocks = _blocks(b"single\ncolumn\n")

    expected_blocks: list[Block] = [Table((("single",), ("column",)))]
    assert blocks == expected_blocks, "a letter was used as the delimiter"


def test_decodes_windows_1251_cells() -> None:
    data = "Город;Население\nОмск;1110836\n".encode("cp1251")

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        Table((("Город", "Население"), ("Омск", "1110836")))
    ]
    assert blocks == expected_blocks, "windows-1251 cells became replacement characters"


def test_strips_the_byte_order_mark() -> None:
    data = "\N{BYTE ORDER MARK}имя;значение\nа;б\n".encode()

    blocks = _blocks(data)

    expected_blocks: list[Block] = [Table((("имя", "значение"), ("а", "б")))]
    assert blocks == expected_blocks, "the byte order mark reached the text"


def test_keeps_text_of_an_unterminated_quote() -> None:
    blocks = _blocks(b'a,"bc\nd\n')

    expected_blocks: list[Block] = [Table((("a", "bc\nd"),))]
    assert blocks == expected_blocks, "an unterminated quote lost text"


def test_strips_each_cell() -> None:
    blocks = _blocks(b"  Kiel ;  24 \nBonn; 3\n")

    expected_blocks: list[Block] = [Table((("Kiel", "24"), ("Bonn", "3")))]
    assert blocks == expected_blocks, "the whitespace around a cell was kept"


def test_keeps_empty_cells_at_the_edges_of_a_row() -> None:
    blocks = _blocks(b"Ost,West,\n,Nord,Sued\n")

    expected_blocks: list[Block] = [Table((("Ost", "West", ""), ("", "Nord", "Sued")))]
    assert blocks == expected_blocks, "an empty column at the edge of a row was lost"


def test_skips_a_row_without_text() -> None:
    blocks = _blocks(b"Kiel;24\n ; \nLubeck;217\n")

    expected_blocks: list[Block] = [Table((("Kiel", "24"), ("Lubeck", "217")))]
    assert blocks == expected_blocks, "a row without text became a table row"


def test_yields_nothing_for_a_file_without_text() -> None:
    blocks = _blocks(b" , \n\n")

    expected_empty: list[Block] = []
    assert blocks == expected_empty, "a file without text yielded a table"


def test_stops_when_the_deadline_has_expired(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = FakeMonotonicClock()
    monkeypatch.setattr(deadline_module, "time", clock)
    context = DocumentContext(Deadline(1), "spaet.csv")
    clock.advance(2.5)

    with pytest.raises(DeadlineExceededError) as caught:
        list(extract_csv(b"x,y\n1,2\n", context))

    expected_message = "processing deadline exceeded"
    assert str(caught.value) == expected_message, "the expired deadline was ignored"


def test_rejects_a_cell_longer_than_the_csv_field_limit() -> None:
    oversized_cell = "ж" * (csv.field_size_limit() + 7)
    data = f"заголовок;{oversized_cell}\n".encode()

    with pytest.raises(CsvFieldTooLargeError) as caught:
        _blocks(data)

    expected_message = "Ячейка CSV слишком большая"
    assert caught.value.public_message == expected_message, (
        "an oversized cell was not reported with its own client message"
    )


def test_reraises_other_csv_errors() -> None:
    data = b"first,second\rstray,cell\n"

    with pytest.raises(csv.Error) as caught:
        _blocks(data)

    expected_message = "new-line character seen in unquoted field"
    assert str(caught.value).startswith(expected_message), (
        "a csv error unrelated to the field limit changed its type"
    )
