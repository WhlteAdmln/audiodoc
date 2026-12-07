# Copyright (c) 2026 Nikolai Zelensky
"""Renderers that turn document blocks into output text."""

from typing import Protocol

from audiodoc.document_engine.blocks import Block


class Renderer(Protocol):
    """Turn one block into text and name the separator that precedes it."""

    def render(self, block: Block) -> str:
        """Return the text of a block, empty when it shows nothing."""

    def separator(self, block: Block) -> str:
        """Return the text that separates a block from the text before it."""
