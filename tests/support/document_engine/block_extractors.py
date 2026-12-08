# Copyright (c) 2026 Nikolai Zelensky
"""Block extractors that record when the pipeline reads their blocks."""

from collections.abc import Generator

from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.extractors.base import DocumentContext


class RecordingExtractor:
    """Append an event to a shared list and yield one paragraph of fixed text."""

    def __init__(self, events: list[str], event: str, text: str) -> None:
        """Remember the shared event list, the event to record and the text."""
        self.events = events
        self.event = event
        self.text = text

    def __call__(self, _data: bytes, _context: DocumentContext) -> Generator[Block]:
        """Record the event when the first block is read and yield the text."""
        self.events.append(self.event)
        yield Paragraph(self.text)
