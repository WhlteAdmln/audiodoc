# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the plain text renderer."""

import pytest

from audiodoc.document_engine.blocks import (
    Block,
    Formula,
    Heading,
    ListBlock,
    ListItem,
    Note,
    Omission,
    Paragraph,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.rendering.text import TextRenderer
from audiodoc.document_engine.text_budget import StopReason


@pytest.mark.parametrize(
    ("block", "expected"),
    [
        (Paragraph("Ваш лист від 3 травня"), "Ваш лист від 3 травня"),
        (Heading(2, "Einleitung"), "Einleitung"),
        (Note("Speaker: pause here"), "Speaker: pause here"),
        (Formula(r"\frac{a}{b}"), r"\frac{a}{b}"),
    ],
    ids=["paragraph", "heading", "note", "formula"],
)
def test_renders_a_text_block_as_its_text(block: Block, expected: str) -> None:
    assert TextRenderer().render(block) == expected, "the block text changed"


@pytest.mark.parametrize(
    ("section", "expected"),
    [
        (Section(SectionKind.PAGE, "12"), "--- Страница 12 ---"),
        (Section(SectionKind.SLIDE, "3"), "--- Слайд 3 ---"),
        (Section(SectionKind.SHEET, "Q4 Итоги"), "--- Лист: Q4 Итоги ---"),
        (Section(SectionKind.CHAPTER, ""), ""),
    ],
    ids=["page", "slide", "sheet", "chapter"],
)
def test_renders_a_section_as_its_label(section: Section, expected: str) -> None:
    assert TextRenderer().render(section) == expected, "the section label changed"


def test_renders_table_rows_as_lines_of_cells() -> None:
    table = Table((("Місто", "°C"), ("Odesa", "-4")))

    expected = "Місто | °C\nOdesa | -4"
    assert TextRenderer().render(table) == expected, "the table rows changed"


def test_renders_nested_list_items_one_per_line() -> None:
    items = (ListItem("Äpfel", (ListItem("Boskop"),)), ListItem("Birnen"))

    expected = "Äpfel\nBoskop\nBirnen"
    assert TextRenderer().render(ListBlock(items, ordered=False)) == expected, (
        "the list items were not rendered in order"
    )


def test_renders_an_omission_as_empty_text() -> None:
    omission = Omission(StopReason.ROW_LIMIT)

    expected_empty = ""
    assert TextRenderer().render(omission) == expected_empty, (
        "an omission rendered text"
    )


@pytest.mark.parametrize(
    ("block", "expected"),
    [
        (Section(SectionKind.PAGE, "5"), "\n\n"),
        (Section(SectionKind.CHAPTER, "IV"), "\n\n"),
        (Section(SectionKind.FILE, "budget-2027.xlsx"), "\n\n"),
        (Section(SectionKind.SLIDE, "8"), "\n"),
        (Section(SectionKind.SHEET, "Rohdaten"), "\n"),
        (Paragraph("Нотатка"), "\n"),
    ],
    ids=["page", "chapter", "file", "slide", "sheet", "paragraph"],
)
def test_separates_a_block_by_its_kind(block: Block, expected: str) -> None:
    assert TextRenderer().separator(block) == expected, "the separator changed"
