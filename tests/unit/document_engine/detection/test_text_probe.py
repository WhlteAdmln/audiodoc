# Copyright (c) 2026 Nikolai Zelensky

"""Tests for detection text probe."""

from audiodoc.document_engine.detection.text_probe import looks_like_text


def test_accepts_windows_1251_text() -> None:
    data = "Отчёт по складу\r\n\tостаток: 40 шт.\f".encode("cp1251")
    assert looks_like_text(data), "windows-1251 text was not recognized as text"


def test_rejects_a_sample_with_a_control_character_that_is_not_utf8() -> None:
    data = "Накладная".encode("cp1251") + b"\x1b\x07"
    assert not looks_like_text(data), (
        "a binary sample with control characters passed as text"
    )


def test_rejects_a_sample_with_a_delete_character_that_is_not_utf8() -> None:
    data = b"\xcf\xee\xf7\xf2\xe0\x7f"
    assert not looks_like_text(data), "a sample with DEL passed as text"


def test_rejects_a_sample_with_a_null_byte() -> None:
    data = b"PK\x00\x03\xe9\xf6"
    assert not looks_like_text(data), "a sample with a NUL byte passed as text"
