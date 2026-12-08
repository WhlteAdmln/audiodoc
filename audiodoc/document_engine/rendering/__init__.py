# Copyright (c) 2026 Nikolai Zelensky
"""Renderers that turn document blocks into output text."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

from audiodoc.document_engine.blocks import Block


@dataclass(frozen=True)
class Fragment:
    """A piece of rendered text with the separator that precedes it.

    A whole fragment is either kept or dropped, never cut, because a part of it
    would break the markup, as a part of a table row does.
    """

    text: str
    separator: str
    whole: bool = False


class Renderer(Protocol):
    """Turn one block into the fragments of its text."""

    def render(self, block: Block) -> Iterator[Fragment]:
        """Yield the fragments of a block, none when it shows nothing."""
