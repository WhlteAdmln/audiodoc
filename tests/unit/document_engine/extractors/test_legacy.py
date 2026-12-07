# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the temporary adapter of string extractors."""

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Omission, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.legacy import adapt
from audiodoc.document_engine.extractors.plain import extract_plain
from audiodoc.document_engine.text_budget import StopReason


def test_turns_the_extracted_text_into_one_paragraph() -> None:
    context = DocumentContext(Deadline(17), "note.txt")

    blocks = list(adapt(extract_plain, 53)("Hello, Київ".encode(), context))

    expected: list[Block] = [Paragraph("Hello, Київ")]
    assert blocks == expected, "the extracted text was not one paragraph"


def test_reports_the_limit_that_stopped_the_extractor() -> None:
    context = DocumentContext(Deadline(13), "draft.md")

    blocks = list(adapt(extract_plain, 4)(b"Hellas 2026", context))

    expected: list[Block] = [Paragraph("Hell"), Omission(StopReason.TEXT_LIMIT)]
    assert blocks == expected, "the stop reason of the extractor was lost"
