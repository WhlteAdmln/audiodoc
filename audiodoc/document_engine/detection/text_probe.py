# Copyright (c) 2026 Nikolai Zelensky
"""Heuristic for identifying text files from their leading bytes."""

import codecs

NULL_BYTE = b"\x00"
SAMPLE_SIZE = 4096


def looks_like_text(data: bytes) -> bool:
    """Return True if the first 4096 bytes look like UTF-8 text.

    A multibyte character cut at the sample boundary is accepted, since the
    rest of it lies beyond the sample.
    """
    sample = data[:SAMPLE_SIZE]

    if NULL_BYTE in sample:
        return False

    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        decoder.decode(sample, final=len(data) <= SAMPLE_SIZE)
    except UnicodeDecodeError:
        return False
    return True
