# Copyright (c) 2026 Nikolai Zelensky
"""Isolated tests for the EPUB extractor (A4 stage)."""

from pathlib import Path

import pytest

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Heading,
    Paragraph,
    Section,
    SectionKind,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.epub import extract_epub
from tests.support.document_engine.archive_rewrites import replace_member
from tests.support.document_engine.builders import (
    create_epub,
    create_epub_chapters,
    create_epub_with_navigation,
)
from tests.support.document_engine.hostile_documents import with_external_entity


def _blocks(data: bytes) -> list[Block]:
    return list(extract_epub(data, DocumentContext(Deadline(10), "roman.epub")))


def _chapter(text: str) -> list[Block]:
    return [Section(SectionKind.CHAPTER, ""), Paragraph(text)]


def test_epub_yields_an_unlabeled_section_and_the_blocks_of_a_chapter() -> None:
    blocks = _blocks(create_epub())
    expected_blocks: list[Block] = [
        Section(SectionKind.CHAPTER, ""),
        Heading(1, "EPUB test"),
        Paragraph("Document engine works!"),
    ]
    assert blocks == expected_blocks, "the chapter was not a section and its blocks"


def test_epub_ignores_the_title_of_a_chapter() -> None:
    chapter = (
        b"<html><head><title>Unknown</title></head>"
        b"<body><p>Ebbe in Cuxhaven</p></body></html>"
    )
    data = replace_member(create_epub(), "EPUB/chapter1.xhtml", chapter)
    blocks = _blocks(data)
    expected_blocks = _chapter("Ebbe in Cuxhaven")
    assert blocks == expected_blocks, "the chapter title became a heading"


def test_epub_skips_a_chapter_without_text() -> None:
    chapter = b"<html><body><p>  </p></body></html>"
    data = replace_member(create_epub(), "EPUB/chapter1.xhtml", chapter)

    blocks = _blocks(data)

    expected_empty: list[Block] = []
    assert blocks == expected_empty, "a chapter without text yielded blocks"


def test_epub_drops_scripts_and_styles() -> None:
    chapter = (
        b"<html><head><style>p{color:red}</style></head>"
        b"<body><script>track(7)</script><p>Hafen von Kiel</p></body></html>"
    )
    data = replace_member(create_epub(), "EPUB/chapter1.xhtml", chapter)

    blocks = _blocks(data)

    expected_blocks = _chapter("Hafen von Kiel")
    assert blocks == expected_blocks, "a script or a style reached the text"


def test_epub_skips_a_navigation_document_named_without_nav() -> None:
    chapter_text = "The tide turned at dawn near Kirkwall."
    data = create_epub_with_navigation(
        "contents.xhtml", "List of chapters", chapter_text
    )

    blocks = _blocks(data)

    expected_blocks = _chapter(chapter_text)
    assert blocks == expected_blocks, "the navigation document added text"


def test_epub_keeps_external_entity_content_out_of_the_text(tmp_path: Path) -> None:
    diary = tmp_path / "diary.txt"
    diary_word = "Tagebuch"
    diary.write_text(f"{diary_word} 1997 geheim", encoding="utf-8")
    data = with_external_entity(
        create_epub(), "EPUB/chapter1.xhtml", "Document engine works!", diary
    )

    blocks = _blocks(data)

    assert diary_word not in repr(blocks), "an external entity was resolved"


def test_epub_drops_an_internal_subset_and_its_unresolved_entity(
    tmp_path: Path,
) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_text("Reykjavik 2041", encoding="utf-8")
    data = with_external_entity(
        create_epub(), "EPUB/chapter1.xhtml", "Document engine works!", notes
    )

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        Section(SectionKind.CHAPTER, ""),
        Heading(1, "EPUB test"),
    ]
    assert blocks == expected_blocks, "the DOCTYPE or the entity reference added text"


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

    blocks = _blocks(data)

    expected_blocks = _chapter(chapter_text)
    assert blocks == expected_blocks, "the prolog changed the chapter text"


def test_epub_reads_chapters_in_spine_order() -> None:
    chapters = (("zwei.xhtml", "Zweites Kapitel"), ("eins.xhtml", "Erstes Kapitel"))
    spine = ("eins.xhtml", "zwei.xhtml")

    blocks = _blocks(create_epub_chapters(chapters, spine))

    expected_blocks = _chapter("Erstes Kapitel") + _chapter("Zweites Kapitel")
    assert blocks == expected_blocks, "the EPUB chapters did not follow the spine"


def test_epub_appends_a_document_missing_from_the_spine() -> None:
    chapters = (("annex.xhtml", "Приложение А"), ("main.xhtml", "Основной текст"))
    spine = ("main.xhtml",)

    blocks = _blocks(create_epub_chapters(chapters, spine))

    expected_blocks = _chapter("Основной текст") + _chapter("Приложение А")
    assert blocks == expected_blocks, "the document outside the spine was not appended"
