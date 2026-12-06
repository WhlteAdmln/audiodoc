# Copyright (c) 2026 Nikolai Zelensky
"""Document engine configs for tests."""

from audiodoc.document_engine.config import DocumentConfig


def document_config() -> DocumentConfig:
    """Return the config of the default settings."""
    return DocumentConfig(max_waiting=4, key="")
