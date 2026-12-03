# Copyright (c) 2026 Nikolai Zelensky
"""Decode plain text that is UTF-8 or windows-1251, the Russian Windows default."""

FALLBACK_ENCODING = "cp1251"


def decode_text(data: bytes) -> str:
    """Return UTF-8 text without its BOM, or windows-1251 text when it is not UTF-8."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode(FALLBACK_ENCODING, errors="replace")
