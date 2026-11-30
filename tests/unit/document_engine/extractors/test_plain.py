# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors plain."""

from audiodoc.common.deadline import Deadline
from audiodoc.common.text_budget import TextBudget
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.plain import extract_plain


def test_plain_extracts_utf8_and_removes_bom() -> None:
    expected_extract_plain = "Hello\nworld"
    assert extract_plain(b"\xef\xbb\xbfHello\nworld") == expected_extract_plain, (
        "the BOM must be removed from UTF-8 text"
    )


def test_plain_replaces_invalid_utf8_bytes() -> None:
    expected_extract_plain = "hello\ufffdworld"
    assert extract_plain(b"hello\xffworld") == expected_extract_plain, (
        "invalid UTF-8 bytes must become replacement characters"
    )


def test_plain_cuts_text_at_the_budget() -> None:
    budget = TextBudget(4)
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_plain("Утро, 6:40".encode(), context=context)

    expected = ("Утро", True)
    actual = (text, budget.truncated)
    assert actual == expected, "the plain text was not cut"
