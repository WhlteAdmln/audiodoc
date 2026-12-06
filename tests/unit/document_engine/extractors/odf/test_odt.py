# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf odt."""

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.document_engine.extractors.odf.odt import extract_odt
from audiodoc.document_engine.text_budget import TextBudget
from tests.support.document_engine.builders import create_odt, create_odt_blocks
from tests.support.document_engine.odf_documents import load_document


def test_odt_extracts_headings_and_paragraphs() -> None:
    text = extract_odf(create_odt(), "odt")

    expected_text = "ODT test\nDocument engine works!"
    assert text == expected_text, "ODF dispatch lost headings or paragraphs"


def test_extract_odt_reads_a_loaded_document() -> None:
    document = load_document(create_odt())

    text = extract_odt(document)

    expected_text = "ODT test\nDocument engine works!"
    assert text == expected_text, "the ODT extractor lost headings or paragraphs"


def test_extract_odt_cuts_text_at_the_budget() -> None:
    document = load_document(create_odt())
    budget = TextBudget(3)
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_odt(document, context=context)

    expected = ("ODT", True)
    actual = (text, budget.truncated)
    assert actual == expected, "the heading was not cut at the budget"


def test_odt_keeps_headings_and_paragraphs_in_document_order() -> None:
    blocks = (
        ("h", "Глава первая"),
        ("p", "Утро в Твери."),
        ("h", "Chapter 2"),
        ("p", "Evening at Kirkwall."),
    )

    text = extract_odf(create_odt_blocks(blocks), "odt")

    expected_text = "Глава первая\nУтро в Твери.\nChapter 2\nEvening at Kirkwall."
    assert text == expected_text, "the ODT headings did not keep the document order"


def test_odt_keeps_a_list_item_between_the_headings_around_it() -> None:
    blocks = (("h", "Zutaten"), ("li", "200 g Mehl"), ("h", "Zubereitung"))

    text = extract_odf(create_odt_blocks(blocks), "odt")

    expected_text = "Zutaten\n200 g Mehl\nZubereitung"
    assert text == expected_text, "the ODT list item did not keep the document order"
