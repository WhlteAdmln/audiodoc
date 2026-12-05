# Copyright (c) 2026 Nikolai Zelensky
"""Extract text blocks from FictionBook 2 documents."""

import xml.etree.ElementTree as ET
from collections.abc import Iterator

from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    make_context,
)
from audiodoc.document_engine.guards.xml_safe import parse_xml
from audiodoc.document_engine.messages import ERROR_MESSAGES

BODY_TAG = "body"
BLOCK_TAGS = {"title", "subtitle", "p", "v", "text-author", "date"}


class _MissingFb2BodyError(DocumentRejectedError):
    """Raised when an FB2 document does not contain a body element."""

    public_message = ERROR_MESSAGES["missing_fb2_body"]


def _iter_text_blocks(element: ET.Element) -> Iterator[str]:
    """Yield text in block-aware order without constructing a whole-book string.

    The walk keeps its own stack, so the nesting depth is not bound by the
    Python recursion limit.
    """
    pending: list[ET.Element | str] = [element]
    while pending:
        item = pending.pop()
        if isinstance(item, str):
            yield item
        elif item.tag.split("}")[-1] in BLOCK_TAGS:
            text = "".join(item.itertext()).strip()
            if text:
                yield text
        else:
            _push_contents(pending, item)


def _push_contents(pending: list[ET.Element | str], element: ET.Element) -> None:
    """Push the text, children and tails of an element so they pop in order."""
    for child in reversed(element):
        if child.tail and child.tail.strip():
            pending.append(child.tail.strip())
        pending.append(child)
    if element.text and element.text.strip():
        pending.append(element.text.strip())


def extract_fb2(data: bytes, *, context: ExtractContext | None = None) -> str:
    """Extract FB2 block text, checking the deadline and budget as it walks."""
    ctx = make_context(context)
    root = parse_xml(data)
    bodies = [item for item in root.iter() if item.tag.split("}")[-1] == BODY_TAG]
    if not bodies:
        raise _MissingFb2BodyError

    result: list[str] = []
    for body in bodies:
        for text in _iter_text_blocks(body):
            ctx.check()
            add_chunk(result, ctx, text)
            if ctx.budget.truncated:
                return "\n".join(result)
    return "\n".join(result)
