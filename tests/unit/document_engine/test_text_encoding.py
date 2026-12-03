# Copyright (c) 2026 Nikolai Zelensky

"""Tests for document engine text encoding."""

from audiodoc.document_engine.text_encoding import decode_text


def test_decodes_utf8_and_strips_the_byte_order_mark() -> None:
    data = "\N{BYTE ORDER MARK}Сводка за март".encode()
    expected = "Сводка за март"
    assert decode_text(data) == expected, "UTF-8 text with a BOM was not decoded"


def test_decodes_text_that_is_not_utf8_as_windows_1251() -> None:
    data = "Привет мир, 12 яблок".encode("cp1251")
    expected = "Привет мир, 12 яблок"
    assert decode_text(data) == expected, "windows-1251 text did not survive decoding"


def test_replaces_the_byte_windows_1251_does_not_define() -> None:
    data = b"\xc4\xe0\x98"
    expected = "Да\ufffd"
    assert decode_text(data) == expected, (
        "an undefined windows-1251 byte did not become a replacement character"
    )
