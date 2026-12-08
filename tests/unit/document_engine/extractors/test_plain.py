# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors plain."""

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.plain import extract_plain


def _blocks(data: bytes) -> list[Block]:
    return list(extract_plain(data, DocumentContext(Deadline(10), "notiz.txt")))


def test_plain_extracts_utf8_and_removes_bom() -> None:
    blocks = _blocks(b"\xef\xbb\xbfHello\nworld")

    expected_blocks: list[Block] = [Paragraph("Hello\nworld")]
    assert blocks == expected_blocks, "the BOM must be removed from UTF-8 text"


def test_plain_decodes_windows_1251_text() -> None:
    blocks = _blocks("Заметка: купить хлеб".encode("cp1251"))

    expected_blocks: list[Block] = [Paragraph("Заметка: купить хлеб")]
    assert blocks == expected_blocks, "windows-1251 text became replacement characters"


def test_plain_yields_nothing_for_an_empty_file() -> None:
    blocks = _blocks(b"")

    expected_empty: list[Block] = []
    assert blocks == expected_empty, "an empty file yielded a block"
