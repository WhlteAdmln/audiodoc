# Copyright (c) 2026 Nikolai Zelensky
"""Run an extractor that returns a string as an extractor of blocks.

The adapter is temporary: each format moves to blocks of its own, and the
adapter goes once no extractor returns a string.
"""

from collections.abc import Callable, Generator

from audiodoc.document_engine.blocks import Block, Omission, Paragraph
from audiodoc.document_engine.extractors.base import (
    BlockExtractor,
    DocumentContext,
    ExtractContext,
)
from audiodoc.document_engine.text_budget import TextBudget


def adapt(extractor: Callable[..., str], limit: int) -> BlockExtractor:
    """Wrap a string extractor that applies a text budget of ``limit`` itself.

    The text becomes one paragraph, followed by an omission when the extractor
    reported a limit, so the result keeps its stop reason.
    """

    def blocks(data: bytes, context: DocumentContext) -> Generator[Block]:
        """Yield the text of the wrapped extractor and the limit that stopped it."""
        budget = TextBudget(limit)
        yield Paragraph(
            extractor(
                data,
                context=ExtractContext(budget, context.deadline, context.filename),
            )
        )
        if budget.truncated:
            yield Omission(budget.stop_reason)

    return blocks
