# Copyright (c) 2026 Nikolai Zelensky
"""Tests for common validation."""

import pytest

from audiodoc.common.validation import is_integer


@pytest.mark.parametrize("value", [0, -17, 2**70])
def test_accepts_plain_integers(value: int) -> None:
    assert is_integer(value) is True, f"{value!r} was not taken for an integer"


@pytest.mark.parametrize("value", [True, False, 3.0, "12", None])
def test_rejects_booleans_and_other_types(value: object) -> None:
    assert is_integer(value) is False, f"{value!r} was taken for an integer"
