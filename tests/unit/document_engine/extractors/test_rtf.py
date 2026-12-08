# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors rtf."""

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.rtf import extract_rtf


def _blocks(data: bytes) -> list[Block]:
    return list(extract_rtf(data, DocumentContext(Deadline(10), "brief.rtf")))


def test_rtf_extractor_preserves_plain_text() -> None:
    blocks = _blocks(rb"{\rtf1 RTF test}")

    expected_blocks: list[Block] = [Paragraph("RTF test")]
    assert blocks == expected_blocks, "plain RTF text must be preserved"


def test_rtf_yields_nothing_for_a_document_without_text() -> None:
    blocks = _blocks(rb"{\rtf1}")

    expected_empty: list[Block] = []
    assert blocks == expected_empty, "an RTF document without text yielded a block"


def test_rtf_decodes_hex_escaped_characters() -> None:
    blocks = _blocks(rb"{\rtf1\ansi\ansicpg1252 \'e9t\'e9 \'e0 Paris}")

    expected_blocks: list[Block] = [Paragraph("été à Paris")]
    assert blocks == expected_blocks, "hex-escaped RTF characters were not decoded"
