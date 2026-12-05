# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the transcription response schema."""

from audiodoc.transcription_engine.http.schemas import TranscribeResponse


def test_transcribe_response_keeps_the_contract_field_names() -> None:
    spoken_text = "Bonjour, ça va?"
    transcription = TranscribeResponse(
        text=spoken_text,
        language="en",
        duration=1.25,
    )
    expected_fields = {
        "text": spoken_text,
        "language": "en",
        "duration": 1.25,
    }

    assert transcription.model_dump() == expected_fields, "transcription fields changed"
