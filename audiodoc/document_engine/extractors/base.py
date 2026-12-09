# Copyright (c) 2026 Nikolai Zelensky
"""Shared extraction context and helpers for document extractors."""

from collections.abc import Callable, Generator, Iterable, Iterator
from dataclasses import dataclass
from operator import attrgetter
from typing import cast
from xml.dom import Node

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block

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


def odf_text_blocks(
    node: object, units: frozenset[tuple[str, str]] = frozenset()
) -> Iterator[object]:
    """Yield the ODF headings, paragraphs and unit elements under a node in order.

    A paragraph nested in another one, as in a frame anchored to it, follows it.
    A unit element is yielded whole instead of its contents.
    """
    stack = [node]
    while stack:
        element = stack.pop()
        qname = attrgetter("qname")(element)
        if qname in _ODF_TEXT_BLOCKS or qname in units:
            yield element
        if qname not in units:
            stack.extend(odf_children(element))


def odf_children(element: object) -> list[object]:
    """Return the child elements of an ODF element, last child first."""
    return [
        child
        for child in reversed(attrgetter("childNodes")(element))
        if attrgetter("nodeType")(child) == Node.ELEMENT_NODE
    ]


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
