# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the Markdown renderer."""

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
    Quote,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.rendering import Fragment
from audiodoc.document_engine.rendering.markdown import MarkdownRenderer
from audiodoc.document_engine.text_budget import StopReason


@pytest.mark.parametrize(
    ("block", "expected"),
    [
        (Paragraph("Ваш лист від 3 травня"), "Ваш лист від 3 травня"),
        (Heading(3, "Einleitung"), "### Einleitung"),
        (Heading(1, "Erste\nzweite Fassung"), "# Erste zweite Fassung"),
        (
            Note("Speaker: pause here\nthen smile"),
            "> Speaker: pause here\n> then smile",
        ),
        (Note("Erstens\n\nZweitens"), "> Erstens\n>\n> Zweitens"),
        (Quote("Wer wagt,\ngewinnt."), "> Wer wagt,\n> gewinnt."),
        (Formula(r"\frac{a}{b}"), r"$$\frac{a}{b}$$"),
        (Paragraph("*не* | _экранируется_"), "*не* | _экранируется_"),
    ],
    ids=[
        "paragraph",
        "heading",
        "heading-with-line-break",
        "note",
        "note-with-blank-line",
        "quote",
        "formula",
        "raw",
    ],
)
def test_renders_a_block_as_markdown(block: Block, expected: str) -> None:
    fragments = tuple(MarkdownRenderer().render(block))
    expected_fragments = (Fragment(expected, "\n\n"),)
    assert fragments == expected_fragments, "the block markup changed"


@pytest.mark.parametrize(
    ("section", "expected"),
    [
        (Section(SectionKind.PAGE, "12"), "<!-- Страница 12 -->"),
        (Section(SectionKind.SLIDE, "3"), "<!-- Слайд 3 -->"),
        (Section(SectionKind.SHEET, "Q4 Итоги"), "## Q4 Итоги"),
        (Section(SectionKind.CHAPTER, "IV. Прибой"), "## IV. Прибой"),
        (Section(SectionKind.FILE, "budget-2027.xlsx"), "## budget-2027.xlsx"),
    ],
    ids=["page", "slide", "sheet", "chapter", "file"],
)
def test_renders_a_section_as_its_label(section: Section, expected: str) -> None:
    fragments = tuple(MarkdownRenderer().render(section))
    expected_fragments = (Fragment(expected, "\n\n"),)
    assert fragments == expected_fragments, "the section label changed"


def test_renders_nothing_for_a_chapter_without_a_label() -> None:
    fragments = tuple(MarkdownRenderer().render(Section(SectionKind.CHAPTER, "")))
    expected_empty: tuple[Fragment, ...] = ()
    assert fragments == expected_empty, "an unlabeled chapter rendered a heading"


def test_renders_an_omission_as_nothing() -> None:
    fragments = tuple(MarkdownRenderer().render(Omission(StopReason.ROW_LIMIT)))
    expected_empty: tuple[Fragment, ...] = ()
    assert fragments == expected_empty, "an omission rendered text"


def test_renders_an_unordered_list_with_nested_items() -> None:
    nested = (ListBlock((ListItem("Boskop"),), ordered=False),)
    items = (ListItem("Äpfel", nested), ListItem("Birnen"))
    fragments = tuple(MarkdownRenderer().render(ListBlock(items, ordered=False)))
    expected = (Fragment("- Äpfel\n  - Boskop\n- Birnen", "\n\n"),)
    assert fragments == expected, "the unordered list markup changed"


def test_numbers_the_items_of_an_ordered_list() -> None:
    items = (ListItem("Підготувати"), ListItem("Вимкнути"), ListItem("Перевірити"))
    fragments = tuple(MarkdownRenderer().render(ListBlock(items, ordered=True)))
    expected = (Fragment("1. Підготувати\n2. Вимкнути\n3. Перевірити", "\n\n"),)
    assert fragments == expected, "the ordered list was not numbered in sequence"


def test_indents_nested_items_by_the_width_of_their_marker() -> None:
    deepest = (ListBlock((ListItem("Bericht"),), ordered=True),)
    nested = (ListBlock((ListItem("Kontrolle", deepest),), ordered=True),)
    tail = ListItem("Schritt 10", nested)
    items = (*(ListItem(f"Schritt {number}") for number in range(1, 10)), tail)
    text = next(iter(MarkdownRenderer().render(ListBlock(items, ordered=True)))).text
    expected = "10. Schritt 10\n    1. Kontrolle\n       1. Bericht"
    assert text.endswith(expected), "a nested item is not indented under its marker"


def test_bullets_an_unordered_list_nested_in_an_ordered_list() -> None:
    nested = (ListBlock((ListItem("Salz"), ListItem("Kümmel")), ordered=False),)
    block = ListBlock((ListItem("Teig würzen", nested),), ordered=True)
    text = next(iter(MarkdownRenderer().render(block))).text
    expected = "1. Teig würzen\n   - Salz\n   - Kümmel"
    assert text == expected, "the nested unordered list was numbered"


def test_numbers_an_ordered_list_nested_in_an_unordered_list() -> None:
    nested = (ListBlock((ListItem("Пашпорт"), ListItem("Квиток")), ordered=True),)
    block = ListBlock((ListItem("Зібрати", nested),), ordered=False)
    text = next(iter(MarkdownRenderer().render(block))).text
    expected = "- Зібрати\n  1. Пашпорт\n  2. Квиток"
    assert text == expected, "the nested ordered list lost its numbers"


def test_joins_the_lines_of_a_list_item_with_a_space() -> None:
    nested = (ListBlock((ListItem("Склад 14\nвторой этаж"),), ordered=False),)
    block = ListBlock((ListItem("Lager\nNord", nested),), ordered=True)
    text = next(iter(MarkdownRenderer().render(block))).text
    expected = "1. Lager Nord\n   - Склад 14 второй этаж"
    assert text == expected, "a line break split the text of a list item"


def test_renders_each_list_nested_in_one_item_by_its_own_type() -> None:
    nested = (
        ListBlock((ListItem("Hammer"),), ordered=True),
        ListBlock((ListItem("Nägel"),), ordered=False),
    )
    block = ListBlock((ListItem("Werkbank", nested),), ordered=False)
    text = next(iter(MarkdownRenderer().render(block))).text
    expected = "- Werkbank\n  1. Hammer\n  - Nägel"
    assert text == expected, "a second nested list took the type of the first"


def test_renders_the_header_of_a_table_with_its_delimiter_row() -> None:
    table = Table((("Місто", "°C"), ("Odesa", "-4")))
    header = next(iter(MarkdownRenderer().render(table)))
    expected = Fragment("| Місто | °C |\n| --- | --- |", "\n\n", whole=True)
    assert header == expected, "the table header is not a whole GFM header"


def test_renders_each_body_row_of_a_table_as_a_whole_line() -> None:
    table = Table((("Stadt", "Grad"), ("Kyiv", "7"), ("Lviv", "12")))
    rows = tuple(MarkdownRenderer().render(table))[1:]
    expected = (
        Fragment("| Kyiv | 7 |", "\n", whole=True),
        Fragment("| Lviv | 12 |", "\n", whole=True),
    )
    assert rows == expected, "a table body row is not a whole line"


def test_pads_short_rows_to_the_widest_row() -> None:
    table = Table((("Код",), ("UA-80", "Київ", "2,9 млн")))
    text = "\n".join(row.text for row in MarkdownRenderer().render(table))
    expected = "| Код |  |  |\n| --- | --- | --- |\n| UA-80 | Київ | 2,9 млн |"
    assert text == expected, "a short row was not padded to the table width"


def test_escapes_a_vertical_bar_in_a_cell() -> None:
    table = Table((("a|b", "x"),))
    header = next(iter(MarkdownRenderer().render(table))).text
    expected = "| a\\|b | x |\n| --- | --- |"
    assert header == expected, "a vertical bar in a cell split the cell"


def test_replaces_line_breaks_in_a_cell_with_spaces() -> None:
    table = Table((("Straße 5\r\n2. Stock\nlinks",),))
    header = next(iter(MarkdownRenderer().render(table))).text
    expected = "| Straße 5 2. Stock links |\n| --- |"
    assert header == expected, "a line break in a cell broke the row"


def test_renders_nothing_for_a_table_without_rows() -> None:
    fragments = tuple(MarkdownRenderer().render(Table(())))
    expected_empty: tuple[Fragment, ...] = ()
    assert fragments == expected_empty, "a table without rows rendered text"
