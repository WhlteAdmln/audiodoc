# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors plain."""

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.plain import extract_plain
from audiodoc.document_engine.text_budget import TextBudget


def test_plain_extracts_utf8_and_removes_bom() -> None:
    expected_extract_plain = "Hello\nworld"
    assert extract_plain(b"\xef\xbb\xbfHello\nworld") == expected_extract_plain, (
        "the BOM must be removed from UTF-8 text"
    )


def test_plain_decodes_windows_1251_text() -> None:
    data = "Заметка: купить хлеб".encode("cp1251")
    expected = "Заметка: купить хлеб"
    assert extract_plain(data) == expected, (
        "windows-1251 text became replacement characters"
    )


def test_plain_cuts_text_at_the_budget() -> None:
    budget = TextBudget(4)
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_plain("Утро, 6:40".encode(), context=context)

    expected = ("Утро", True)
    actual = (text, budget.truncated)
    assert actual == expected, "the plain text was not cut"
