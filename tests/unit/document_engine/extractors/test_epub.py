# Copyright (c) 2026 Nikolai Zelensky
"""Isolated tests for the EPUB extractor (A4 stage)."""

from pathlib import Path

import pytest

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.epub import extract_epub
from audiodoc.document_engine.text_budget import TextBudget
from tests.support.document_engine.archive_rewrites import replace_member
from tests.support.document_engine.builders import (
    create_epub,
    create_epub_chapters,
    create_epub_with_navigation,
)
from tests.support.document_engine.hostile_documents import with_external_entity


@pytest.mark.parametrize("fragment", ["EPUB test", "Document engine works!"])
def test_epub_extracts_chapter_content_and_skips_navigation(fragment: str) -> None:
    text = extract_epub(create_epub())

    assert fragment in text, "the chapter content is missing"


def test_epub_skips_a_navigation_document_named_without_nav() -> None:
    chapter_text = "The tide turned at dawn near Kirkwall."
    data = create_epub_with_navigation(
        "contents.xhtml", "List of chapters", chapter_text
    )

    text = extract_epub(data)

    assert text == chapter_text, "the navigation document added text"


def test_epub_cuts_chapter_text_at_the_budget() -> None:
    budget = TextBudget(4)
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_epub(create_epub(), context=context)

    expected = ("EPUB", True)
    actual = (text, budget.truncated)
    assert actual == expected, "the chapter text was not cut at the budget"


def test_epub_keeps_external_entity_content_out_of_the_text(tmp_path: Path) -> None:
    diary = tmp_path / "diary.txt"
    diary_word = "Tagebuch"
    diary.write_text(f"{diary_word} 1997 geheim", encoding="utf-8")
    data = with_external_entity(
        create_epub(), "EPUB/chapter1.xhtml", "Document engine works!", diary
    )

    text = extract_epub(data)

    assert diary_word not in text, "an external entity was resolved into the text"


def test_epub_drops_an_internal_subset_and_its_unresolved_entity(
    tmp_path: Path,
) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_text("Reykjavik 2041", encoding="utf-8")
    data = with_external_entity(
        create_epub(), "EPUB/chapter1.xhtml", "Document engine works!", notes
    )

    text = extract_epub(data)

    expected = "EPUB test"
    assert text == expected, "the DOCTYPE or the entity reference added text"


@pytest.mark.parametrize(
    "prolog",
    [
        '<?xml version="1.0"?><!DOCTYPE html [<!-- a ]> b --><!ENTITY % n "Oslo">]>',
        "<!DOCTYPE html>",
        "<!doctype html>",
    ],
)
def test_epub_reads_the_chapter_after_a_prolog_without_entities(prolog: str) -> None:
    chapter_text = "Fjord crossing at 06:40 from Bergen."
    chapter = f"{prolog}<html><body><p>{chapter_text}</p></body></html>"
    data = replace_member(create_epub(), "EPUB/chapter1.xhtml", chapter.encode("utf-8"))

    text = extract_epub(data)

    assert text == chapter_text, "the prolog changed the chapter text"


def test_epub_reads_chapters_in_spine_order() -> None:
    chapters = (("zwei.xhtml", "Zweites Kapitel"), ("eins.xhtml", "Erstes Kapitel"))
    spine = ("eins.xhtml", "zwei.xhtml")

    text = extract_epub(create_epub_chapters(chapters, spine))

    expected_text = "Erstes Kapitel\n\nZweites Kapitel"
    assert text == expected_text, "the EPUB chapters did not follow the spine"


def test_epub_appends_a_document_missing_from_the_spine() -> None:
    chapters = (("annex.xhtml", "Приложение А"), ("main.xhtml", "Основной текст"))
    spine = ("main.xhtml",)

    text = extract_epub(create_epub_chapters(chapters, spine))

    expected_text = "Основной текст\n\nПриложение А"
    assert text == expected_text, "the document outside the spine was not appended"
