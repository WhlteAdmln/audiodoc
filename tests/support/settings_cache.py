# Copyright (c) 2026 Nikolai Zelensky
"""Isolate tests that read the process-wide settings from the environment."""

from collections.abc import Iterator

import pytest

from audiodoc.config import reset_settings_cache


@pytest.fixture(name="fresh_settings_cache")
def fixture_fresh_settings_cache() -> Iterator[None]:
    """Start with an empty settings cache and leave none behind."""
    reset_settings_cache()
    yield
    reset_settings_cache()
