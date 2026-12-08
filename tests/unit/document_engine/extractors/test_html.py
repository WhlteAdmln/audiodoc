# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors html."""

import pytest

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.html import extract_html


def _blocks(data: bytes) -> list[Block]:
    return list(extract_html(data, DocumentContext(Deadline(10), "seite.html")))


@pytest.fixture(name="extracted_blocks")
def fixture_extracted_blocks() -> list[Block]:
    """Extract the blocks of a page with content and non-content elements."""
    data = (
        b"<html><body><h1>Visible</h1><script>secret()</script>"
        b"<style>.hidden{}</style><noscript>fallback</noscript>"
        b"<nav>Menu Startseite</nav><p>Text</p></body></html>"
    )
    return _blocks(data)


def test_html_yields_the_content_text_as_one_paragraph(
    extracted_blocks: list[Block],
) -> None:
    expected_blocks: list[Block] = [Paragraph("Visible\nText")]
    assert extracted_blocks == expected_blocks, "the content text was not one block"


@pytest.mark.parametrize("hidden_text", ["secret", "fallback", ".hidden", "Menu"])
def test_html_removes_non_content_elements(
    extracted_blocks: list[Block],
    hidden_text: str,
) -> None:
    assert hidden_text not in repr(extracted_blocks), (
        f"non-content text {hidden_text!r} was extracted"
    )


def test_html_puts_each_text_node_on_its_own_line() -> None:
    blocks = _blocks(b"<p>Ein <b>kurzer</b> Satz</p>")

    expected_blocks: list[Block] = [Paragraph("Ein\nkurzer\nSatz")]
    assert blocks == expected_blocks, "the text nodes were not split into lines"


def test_html_yields_nothing_for_a_page_without_text() -> None:
    blocks = _blocks(b"<html><body> <script>idle()</script> </body></html>")

    expected_empty: list[Block] = []
    assert blocks == expected_empty, "a page without text yielded a block"
