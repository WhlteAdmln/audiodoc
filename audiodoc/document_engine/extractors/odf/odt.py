# Copyright (c) 2026 Nikolai Zelensky
"""Extract ODT headings and paragraphs within the shared character budget."""

from itertools import chain
from operator import attrgetter

from odf import teletype

from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    make_context,
    odf_text_blocks,
)


def extract_odt(document: object, *, context: ExtractContext | None = None) -> str:
    """Extract ODT headings and paragraphs in order, stopping when the budget fills.

    The body comes first; the page headers and footers of the styles follow it.
    """
    ctx = make_context(context)
    result: list[str] = []
    for element in chain.from_iterable(
        odf_text_blocks(part) for part in _parts(document)
    ):
        ctx.check()
        text = teletype.extractText(element).strip()
        if text:
            add_chunk(result, ctx, text)
        if ctx.budget.truncated:
            return "\n".join(result)
    ctx.check()
    return "\n".join(result)


def _parts(document: object) -> list[object]:
    """Return the document body followed by the other top-level parts."""
    body = attrgetter("body")(document)
    return [
        body,
        *(
            part
            for part in attrgetter("topnode.childNodes")(document)
            if part is not body
        ),
    ]
