# Copyright (c) 2026 Nikolai Zelensky
"""Small valid audio and video factories for transcription engine tests.

All functions return bytes so callers can create files
in an isolated pytest temporary directory (tmp_path).
"""

import math
import sys
import wave
from array import array
from fractions import Fraction
from importlib import import_module
from io import BytesIO

_LITTLE_ENDIAN = "little"


def create_wav() -> bytes:
    """Create a short mono WAV audio file."""
    sample_rate = 16_000
    sample_count = sample_rate // 4
    samples = array(
        "h",
        (
            int(
                8_000 * math.sin(2 * math.pi * 440 * index / sample_rate),
            )
            for index in range(sample_count)
        ),
    )
    if sys.byteorder != _LITTLE_ENDIAN:
        samples.byteswap()

    output = BytesIO()
    with wave.Wave_write(output) as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(samples.tobytes())
    return output.getvalue()


def create_ogg_opus() -> bytes:
    """Create a short OGG audio file encoded with Opus through PyAV."""
    av = import_module("av")
    numpy = import_module("numpy")
    sample_rate = 48_000
    sample_count = sample_rate // 5
    positions = numpy.arange(sample_count, dtype=numpy.float32)
    samples = (
        (0.1 * numpy.sin(2 * numpy.pi * 440 * positions / sample_rate))
        .astype(numpy.float32)
        .reshape(1, sample_count)
    )

    output = BytesIO()
    with av.open(output, mode="w", format="ogg") as container:
        stream = container.add_stream("libopus", rate=sample_rate)
        stream.layout = "mono"
        frame = av.AudioFrame.from_ndarray(
            samples,
            format="fltp",
            layout="mono",
        )
        frame.sample_rate = sample_rate
        frame.pts = 0
        frame.time_base = Fraction(1, sample_rate)
        for packet in stream.encode(frame):
            container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return output.getvalue()


def create_silent_video() -> bytes:
    """Create a short Matroska file with one video stream and no audio stream."""
    return _single_frame("matroska", "ffv1", "yuv420p")


def create_still_image() -> bytes:
    """Create a PNG image, a file with one picture and no audio stream."""
    return _single_frame("image2pipe", "png", "rgb24")


def _single_frame(container_format: str, codec: str, pixel_format: str) -> bytes:
    av = import_module("av")
    numpy = import_module("numpy")
    output = BytesIO()
    with av.open(output, mode="w", format=container_format) as container:
        stream = container.add_stream(codec, rate=5)
        stream.width = 16
        stream.height = 16
        stream.pix_fmt = pixel_format
        pixels = numpy.full((16, 16, 3), 90, dtype=numpy.uint8)
        frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
        for packet in stream.encode(frame):
            container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return output.getvalue()
