# Copyright (c) 2026 Nikolai Zelensky
"""Heuristic for identifying text files from their leading bytes."""

import codecs
import unicodedata

from audiodoc.document_engine.text_encoding import FALLBACK_ENCODING

NULL_BYTE = b"\x00"
SAMPLE_SIZE = 4096
_TEXT_CONTROLS = frozenset("\t\n\f\r")
_CONTROL = "Cc"


def looks_like_text(data: bytes) -> bool:
    """Return True if the first 4096 bytes look like UTF-8 or windows-1251 text.

    A multibyte character cut at the sample boundary is accepted, since the
    rest of it lies beyond the sample. A sample that is not UTF-8 is text only
    when it has no control character other than tab, line feed, form feed and
    carriage return.
    """
    sample = data[:SAMPLE_SIZE]
    if NULL_BYTE in sample:
        return False
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        decoder.decode(sample, final=len(data) <= SAMPLE_SIZE)
    except UnicodeDecodeError:
        return not any(
            unicodedata.category(char) == _CONTROL and char not in _TEXT_CONTROLS
            for char in sample.decode(FALLBACK_ENCODING, errors="replace")
        )
    return True
