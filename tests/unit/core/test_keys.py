# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the API key list splitting."""

from audiodoc.core.keys import split_keys


def test_splits_keys_and_drops_blank_parts() -> None:
    value = " audio-A1 ,, doc-ключ-2 , "
    expected = ("audio-A1", "doc-ключ-2")
    assert split_keys(value) == expected, "keys were not split as a list"
