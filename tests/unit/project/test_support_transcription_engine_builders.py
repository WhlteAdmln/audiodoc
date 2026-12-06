# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the audio builders of the transcription engine test support."""

import wave
from io import BytesIO

import av

from tests.support.transcription_engine import builders


def test_wav_builder_creates_non_empty_mono_16_khz_audio() -> None:
    with wave.open(BytesIO(builders.create_wav()), "rb") as audio:
        actual = (audio.getnchannels(), audio.getframerate(), audio.getnframes() > 0)

    expected = (1, 16_000, True)
    assert actual == expected, "wrong WAV channels, frame rate or frame count"


def test_ogg_opus_builder_creates_opus_stream() -> None:
    expected_type = "audio"
    with av.open(BytesIO(builders.create_ogg_opus()), mode="r") as container:
        codec_names = [
            stream.codec_context.name
            for stream in container.streams
            if stream.type == expected_type
        ]

    expected_names = ["opus"]
    assert codec_names == expected_names, "the OGG file has no single Opus stream"


def test_ogg_opus_builder_creates_decodable_audio() -> None:
    with av.open(BytesIO(builders.create_ogg_opus()), mode="r") as container:
        expected_type = "audio"
        audio_stream = next(
            stream for stream in container.streams if stream.type == expected_type
        )
        frames = list(container.decode(audio=audio_stream.index))

    assert frames, "the Opus stream decodes to no frames"


def test_silent_video_builder_creates_only_a_video_stream() -> None:
    with av.open(BytesIO(builders.create_silent_video()), mode="r") as container:
        stream_types = [stream.type for stream in container.streams]

    expected_types = ["video"]
    assert stream_types == expected_types, "the video file has other streams"


def test_still_image_builder_creates_only_a_video_stream() -> None:
    with av.open(BytesIO(builders.create_still_image()), mode="r") as container:
        stream_types = [stream.type for stream in container.streams]

    expected_types = ["video"]
    assert stream_types == expected_types, "the still image has other streams"
