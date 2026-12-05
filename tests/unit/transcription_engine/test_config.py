# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the transcription engine config."""

from audiodoc.transcription_engine.config import AUTO_LANGUAGE, whisper_language_codes


def test_whisper_language_codes_include_russian() -> None:
    code = "ru"
    assert code in whisper_language_codes(), "Russian is not a Whisper language"


def test_whisper_language_codes_exclude_the_automatic_detection_value() -> None:
    assert AUTO_LANGUAGE not in whisper_language_codes(), (
        "the automatic detection value is not a language code"
    )
