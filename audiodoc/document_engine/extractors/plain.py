# Copyright (c) 2026 Nikolai Zelensky
"""Extract plain text and Markdown while applying the shared output budget."""

from audiodoc.document_engine.extractors.base import ExtractContext, make_context
from audiodoc.document_engine.text_encoding import decode_text


def extract_plain(
    data: bytes,
    *,
    context: ExtractContext | None = None,
) -> str:
    """Decode TXT/Markdown and return only the remaining text budget."""
    ctx = make_context(context)
    ctx.check()
    return ctx.budget.add(decode_text(data))
