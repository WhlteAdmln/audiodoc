# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the block assembler."""

from collections.abc import Iterator

import pytest

from audiodoc.core import deadline as deadline_module
from audiodoc.core.deadline import Deadline, DeadlineExceededError
from audiodoc.document_engine.assembler import Assembler
from audiodoc.document_engine.blocks import (
    Block,
    Omission,
    Paragraph,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.rendering.markdown import MarkdownRenderer
from audiodoc.document_engine.text_budget import StopReason, TextBudget
from tests.support.core.clock import FakeMonotonicClock


def test_joins_paragraphs_with_a_blank_line() -> None:
    blocks: list[Block] = [Paragraph("Ёлка у ворот"), Paragraph("dawn 7:42")]

    assembly = Assembler(MarkdownRenderer(), TextBudget(97), Deadline(41)).assemble(
        blocks
    )

    expected = "Ёлка у ворот\n\ndawn 7:42"
    assert assembly.text == expected, "paragraphs were not joined by a blank line"


def test_separates_pages_and_their_text_with_blank_lines() -> None:
    blocks: list[Block] = [
        Section(SectionKind.PAGE, "1"),
        Paragraph("Vorwort"),
        Section(SectionKind.PAGE, "2"),
        Paragraph("Kapitel II"),
    ]

    assembly = Assembler(MarkdownRenderer(), TextBudget(311), Deadline(37)).assemble(
        blocks
    )

    expected = "<!-- Страница 1 -->\n\nVorwort\n\n<!-- Страница 2 -->\n\nKapitel II"
    assert assembly.text == expected, "pages were not separated by a blank line"


def test_keeps_the_blank_line_of_an_unlabeled_chapter() -> None:
    blocks: list[Block] = [
        Paragraph("Глава перша"),
        Section(SectionKind.CHAPTER, ""),
        Paragraph("Chapter two, 1867"),
    ]

    assembly = Assembler(MarkdownRenderer(), TextBudget(173), Deadline(53)).assemble(
        blocks
    )

    expected = "Глава перша\n\nChapter two, 1867"
    assert assembly.text == expected, "an unlabeled chapter lost its blank line"


def test_cuts_a_paragraph_at_the_budget() -> None:
    blocks: list[Block] = [Paragraph("Grüße aus Kyiv")]

    assembly = Assembler(MarkdownRenderer(), TextBudget(6), Deadline(19)).assemble(
        blocks
    )

    expected = "Grüße "
    assert assembly.text == expected, "the paragraph was not cut at the budget"


def test_reports_the_text_limit_for_a_cut_paragraph() -> None:
    blocks: list[Block] = [Paragraph("Ninety-nine bottles")]

    assembly = Assembler(MarkdownRenderer(), TextBudget(8), Deadline(23)).assemble(
        blocks
    )

    assert assembly.stop_reason is StopReason.TEXT_LIMIT, "the cut was not reported"


def test_stops_pulling_blocks_after_a_cut() -> None:
    pulled: list[str] = []

    def blocks() -> Iterator[Block]:
        pulled.append("Prolog")
        yield Paragraph("Prolog der Saga")
        pulled.append("Epilog")
        yield Paragraph("Epilog")

    Assembler(MarkdownRenderer(), TextBudget(5), Deadline(29)).assemble(blocks())

    expected = ["Prolog"]
    assert pulled == expected, "a block was pulled after the budget was spent"


def test_cuts_a_table_at_a_row_boundary() -> None:
    blocks: list[Block] = [Table((("Stadt", "Grad"), ("Kyiv", "7"), ("Lviv", "12")))]

    assembly = Assembler(MarkdownRenderer(), TextBudget(50), Deadline(31)).assemble(
        blocks
    )

    expected = "| Stadt | Grad |\n| --- | --- |\n| Kyiv | 7 |"
    assert assembly.text == expected, "a table row was cut in the middle"


def test_reports_the_text_limit_for_a_dropped_table_row() -> None:
    blocks: list[Block] = [Table((("Ост", "3,5"), ("Захід", "11")))]

    assembly = Assembler(MarkdownRenderer(), TextBudget(12), Deadline(43)).assemble(
        blocks
    )

    assert assembly.stop_reason is StopReason.TEXT_LIMIT, "the dropped row was lost"


def test_keeps_every_row_of_a_table_that_fits() -> None:
    blocks: list[Block] = [Table((("Kyiv", "7"), ("Lviv", "12")))]

    assembly = Assembler(MarkdownRenderer(), TextBudget(67), Deadline(59)).assemble(
        blocks
    )

    expected = "| Kyiv | 7 |\n| --- | --- |\n| Lviv | 12 |"
    assert assembly.text == expected, "a row of a table that fits was dropped"


def test_drops_a_table_header_that_does_not_fit_with_its_delimiter_row() -> None:
    blocks: list[Block] = [Table((("Ост", "3,5"), ("Захід", "11")))]

    assembly = Assembler(MarkdownRenderer(), TextBudget(20), Deadline(43)).assemble(
        blocks
    )

    expected_empty = ""
    assert assembly.text == expected_empty, "a table header lost its delimiter row"


def test_keeps_the_first_of_two_omissions() -> None:
    blocks: list[Block] = [
        Omission(StopReason.ROW_LIMIT),
        Omission(StopReason.COLUMN_LIMIT),
    ]

    assembly = Assembler(MarkdownRenderer(), TextBudget(71), Deadline(43)).assemble(
        blocks
    )

    assert assembly.stop_reason is StopReason.ROW_LIMIT, "a later omission won"


def test_renders_nothing_for_an_omission() -> None:
    blocks: list[Block] = [
        Paragraph("Ось"),
        Omission(StopReason.ROW_LIMIT),
        Paragraph("тут"),
    ]

    assembly = Assembler(MarkdownRenderer(), TextBudget(61), Deadline(17)).assemble(
        blocks
    )

    expected = "Ось\n\nтут"
    assert assembly.text == expected, "an omission changed the text"


def test_reports_the_reason_of_an_omission() -> None:
    blocks: list[Block] = [Paragraph("Q3 revenue"), Omission(StopReason.ROW_LIMIT)]

    assembly = Assembler(MarkdownRenderer(), TextBudget(89), Deadline(13)).assemble(
        blocks
    )

    assert assembly.stop_reason is StopReason.ROW_LIMIT, "the omission was not reported"


def test_keeps_the_first_stop_reason() -> None:
    blocks: list[Block] = [
        Omission(StopReason.COLUMN_LIMIT),
        Paragraph("Überlänge im Satz"),
    ]

    assembly = Assembler(MarkdownRenderer(), TextBudget(4), Deadline(11)).assemble(
        blocks
    )

    expected = StopReason.COLUMN_LIMIT
    assert assembly.stop_reason is expected, "a later reason replaced the first one"


def test_reports_no_stop_for_text_that_fills_the_budget_exactly() -> None:
    blocks: list[Block] = [Paragraph("12345")]

    assembly = Assembler(MarkdownRenderer(), TextBudget(5), Deadline(7)).assemble(
        blocks
    )

    assert assembly.stop_reason is StopReason.NONE, "an exact fit was reported as cut"


def test_reports_the_text_limit_for_a_block_after_a_full_budget() -> None:
    blocks: list[Block] = [Paragraph("Alpha"), Paragraph("ω")]

    assembly = Assembler(MarkdownRenderer(), TextBudget(5), Deadline(47)).assemble(
        blocks
    )

    assert assembly.stop_reason is StopReason.TEXT_LIMIT, "the dropped block was lost"


def test_checks_the_deadline_between_blocks(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = FakeMonotonicClock()
    monkeypatch.setattr(deadline_module, "time", clock)
    pulled: list[str] = []

    def blocks() -> Iterator[Block]:
        clock.advance(31)
        yield Paragraph("Vorwort")
        pulled.append("Nachwort")
        yield Paragraph("Nachwort")

    assembler = Assembler(MarkdownRenderer(), TextBudget(83), Deadline(30))
    stream = blocks()

    with pytest.raises(DeadlineExceededError):
        assembler.assemble(stream)

    expected_empty: list[str] = []
    assert pulled == expected_empty, "a block was pulled after the deadline"
