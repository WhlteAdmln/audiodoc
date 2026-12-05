# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors rtf."""

from importlib import import_module

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.rtf import extract_rtf
from audiodoc.document_engine.text_budget import TextBudget


def test_rtf_extractor_preserves_plain_text() -> None:
    rtf_module = import_module("audiodoc.document_engine.extractors.rtf")
    plain_text = "RTF test"
    assert plain_text in rtf_module.extract_rtf(b"{\\rtf1 RTF test}"), (
        "plain RTF text must be preserved"
    )


def test_rtf_cuts_text_at_the_budget() -> None:
    budget = TextBudget(3)
    context = ExtractContext(budget=budget, deadline=Deadline(10))

    text = extract_rtf(rb"{\rtf1 Wort und Satz}", context=context)

    expected = ("Wor", True)
    actual = (text, budget.truncated)
    assert actual == expected, "the RTF text was not cut"


def test_rtf_decodes_hex_escaped_characters() -> None:
    text = extract_rtf(rb"{\rtf1\ansi\ansicpg1252 \'e9t\'e9 \'e0 Paris}")

    expected = "été à Paris"
    assert text == expected, "hex-escaped RTF characters were not decoded"
