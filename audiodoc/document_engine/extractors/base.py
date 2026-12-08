# Copyright (c) 2026 Nikolai Zelensky
"""Shared extraction context and helpers for bounded document extractors."""

from collections.abc import Callable, Generator, Iterable, Iterator
from dataclasses import dataclass
from operator import attrgetter
from typing import TypeVar, cast
from xml.dom import Node

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block
from audiodoc.document_engine.limits import (
    DOCUMENT_PROCESSING_TIMEOUT,
    MAX_EXTRACTED_TEXT_LENGTH,
)
from audiodoc.document_engine.text_budget import StopReason, TextBudget

_Row = TypeVar("_Row")
_ODF_TEXT_BLOCKS = frozenset(
    ("urn:oasis:names:tc:opendocument:xmlns:text:1.0", name) for name in ("h", "p")
)


def odf_elements(document: object, element_type: object) -> Iterable[object]:
    """Return ODF elements without depending on the library's missing stubs."""
    getter = cast(
        "Callable[[object], Iterable[object]]",
        attrgetter("getElementsByType")(document),
    )
    return getter(element_type)


def odf_text_blocks(node: object) -> Iterator[object]:
    """Yield the ODF headings and paragraphs under a node in document order.

    A paragraph nested in another one, as in a frame anchored to it, follows it.
    """
    stack = [node]
    while stack:
        element = stack.pop()
        if attrgetter("qname")(element) in _ODF_TEXT_BLOCKS:
            yield element
        stack.extend(
            child
            for child in reversed(attrgetter("childNodes")(element))
            if attrgetter("nodeType")(child) == Node.ELEMENT_NODE
        )


def odf_attribute(element: object, name: str) -> object:
    """Read an ODF attribute without depending on the library's missing stubs."""
    getter = cast("Callable[[str], object]", attrgetter("getAttribute")(element))
    return getter(name)


@dataclass(frozen=True)
class DocumentContext:
    """Carry the deadline and the source name of one document to its extractor."""

    deadline: Deadline
    filename: str = ""


BlockExtractor = Callable[[bytes, DocumentContext], Generator[Block]]


@dataclass
class ExtractContext:
    """Carry the shared text budget, deadline, and source name through extraction."""

    budget: TextBudget
    deadline: Deadline
    filename: str = ""

    def check(self) -> None:
        """Raise when the document's shared processing deadline has expired."""
        self.deadline.check()


def make_context(
    context: ExtractContext | None = None,
    *,
    deadline: Deadline | None = None,
    filename: str = "",
) -> ExtractContext:
    """Return a supplied extraction context or create a backward-compatible one."""
    if context is not None:
        return context
    return ExtractContext(
        budget=TextBudget(MAX_EXTRACTED_TEXT_LENGTH),
        deadline=deadline or Deadline(DOCUMENT_PROCESSING_TIMEOUT),
        filename=filename,
    )


def add_chunk(
    chunks: list[str],
    context: ExtractContext,
    text: str,
    *,
    separator_length: int = 1,
) -> bool:
    """Add a non-empty chunk if it fits the shared budget.

    Returns:
        Whether the budget is truncated after the chunk.

    """
    piece = context.budget.add(text, separator_length=separator_length)
    if piece:
        chunks.append(piece)
    return context.budget.truncated


def is_budget_spent(context: ExtractContext) -> bool:
    """Return whether the text budget is full and text has already been cut.

    A row or column cap marks the result truncated without stopping extraction;
    only a full budget stops it.
    """
    return context.budget.exhausted and context.budget.truncated


def add_rows(
    chunks: list[str],
    context: ExtractContext,
    rows: Iterable[_Row],
    render: Callable[[_Row], str],
    *,
    max_rows: int,
) -> None:
    """Add each non-empty row until ``max_rows`` or the shared budget ends.

    A row after ``max_rows`` marks the result truncated by the row limit.
    """
    for row_number, row in enumerate(rows, start=1):
        if row_number > max_rows:
            context.budget.mark_truncated(StopReason.ROW_LIMIT)
            break
        context.check()
        line = render(row)
        if line.strip():
            add_chunk(chunks, context, line)
        if is_budget_spent(context):
            break


def finish_extraction(chunks: list[str], context: ExtractContext) -> str:
    """Check the deadline once more and join the extracted chunks."""
    context.check()
    return "\n".join(chunks)
