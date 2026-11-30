# Copyright (c) 2026 Nikolai Zelensky

"""Tests for odf odt."""

from audiodoc.common.deadline import Deadline
from audiodoc.common.text_budget import TextBudget
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.document_engine.extractors.odf.odt import extract_odt
from tests.support.builders import create_odt
from tests.support.odf_documents import load_document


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
