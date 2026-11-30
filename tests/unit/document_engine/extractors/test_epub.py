# Copyright (c) 2026 Nikolai Zelensky
"""Isolated tests for the EPUB extractor (A4 stage)."""

from pathlib import Path

import pytest

from audiodoc.common.deadline import Deadline
from audiodoc.common.text_budget import TextBudget
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.epub import extract_epub
from tests.support.builders import create_epub, create_epub_with_navigation
from tests.support.hostile_documents import with_external_entity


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
