# Copyright (c) 2026 Nikolai Zelensky

"""Tests for transcription service."""

import asyncio
import threading
import wave
from collections.abc import Callable
from contextlib import closing
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

import audiodoc.transcription.service as transcription_service
from audiodoc.common import deadline as deadline_module
from audiodoc.common.work_queue import WorkQueue
from audiodoc.config import Settings
from audiodoc.errors.transcription import (
    AudioTooLongError,
    InvalidAudioError,
    ModelNotReadyError,
    TranscriptionTimeoutError,
)
from audiodoc.transcription.model import ModelHolder
from tests.support.builders import (
    create_ocr_image,
    create_ogg_opus,
    create_silent_video,
    create_wav,
)
from tests.support.clock import FakeMonotonicClock
from tests.support.whisper import FakeWhisperModel, loaded_model_holder


def _test_queue(max_waiting: int = 4) -> WorkQueue:
    return WorkQueue(workers=1, max_waiting=max_waiting)


def _empty_wav() -> bytes:
    output = BytesIO()
    with closing(wave.Wave_write(output)) as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16_000)
    return output.getvalue()


def _wrong_codec_wav() -> bytes:
    payload = bytearray(create_wav())
    payload[20:22] = b"\xff\xff"
    return bytes(payload)


class _UnexpectedSegmentIterationError(AssertionError):
    """Raised when the test consumes segments for overlong audio."""

    def __init__(self) -> None:
        """Initialize the test assertion error."""
        super().__init__("segments must not be consumed")


def test_transcribe_file_runs_model_in_worker_thread(tmp_path: Path) -> None:
    path = tmp_path / "audio.ogg"
    path.write_bytes(create_wav())
    model = FakeWhisperModel()
    configured_model_holder = loaded_model_holder(model)
    main_thread_id = threading.get_ident()

    result = asyncio.run(
        transcription_service.transcribe_file(
            path,
            configured_model_holder=configured_model_holder,
            configured_settings=Settings(),
            queue=_test_queue(),
        )
    )

    actual = (model.thread_id != main_thread_id, result)
    expected = (True, {"text": "recognized text", "language": "ru", "duration": 1.5})
    assert actual == expected, "the model must run off the event loop thread"


def test_transcribe_file_rejects_audio_over_duration_before_iterating_segments(
    tmp_path: Path,
) -> None:
    path = tmp_path / "audio.ogg"
    path.write_bytes(create_wav())

    def transcribe(_path: object, **_kwargs: object) -> object:
        def segments() -> object:
            raise _UnexpectedSegmentIterationError
            yield None

        return segments(), SimpleNamespace(language="ru", duration=9999)

    too_long_model = SimpleNamespace(transcribe=transcribe)

    configured_model_holder = loaded_model_holder(too_long_model)
    configured_settings = Settings(MAX_AUDIO_DURATION=450)

    with pytest.raises(AudioTooLongError) as error:
        asyncio.run(
            transcription_service.transcribe_file(
                path,
                configured_model_holder=configured_model_holder,
                configured_settings=configured_settings,
                queue=_test_queue(),
            )
        )

    expected_public_message = (
        "Аудио слишком длинное. Максимальная длительность: 450 \u0441."
    )
    assert error.value.public_message == expected_public_message, (
        "the duration limit was not reported"
    )


def test_transcribe_file_reports_model_not_ready(tmp_path: Path) -> None:
    path = tmp_path / "audio.ogg"
    path.write_bytes(b"audio")
    configured_model_holder = ModelHolder()

    with pytest.raises(ModelNotReadyError) as error:
        asyncio.run(
            transcription_service.transcribe_file(
                path,
                configured_model_holder=configured_model_holder,
                configured_settings=Settings(),
                queue=_test_queue(),
            )
        )

    expected_code = "model_not_ready"
    assert error.value.code == expected_code, "an unloaded model was not reported"


def test_transcribe_file_requires_model_holder(tmp_path: Path) -> None:
    with pytest.raises(TypeError) as error:
        # pylint: disable-next=missing-kwoa  # the call omits it on purpose
        transcription_service.transcribe_file(
            tmp_path / "audio.ogg",
            configured_settings=Settings(),
            queue=_test_queue(),
        )

    missing_argument = "configured_model_holder"
    assert missing_argument in str(error.value), "the missing holder was not named"


@pytest.fixture(
    name="decoding_settings",
    params=[(create_wav, "en", 3), (create_ogg_opus, "ru", 7)],
    ids=["wav-en", "ogg-opus-ru"],
)
def fixture_decoding_settings(
    request: pytest.FixtureRequest,
) -> tuple[Callable[[], bytes], str, int]:
    """Return an audio builder with the Whisper language and beam size to set."""
    return cast("tuple[Callable[[], bytes], str, int]", request.param)


@pytest.fixture(name="decoded_run")
def fixture_decoded_run(
    decoding_settings: tuple[Callable[[], bytes], str, int],
    tmp_path: Path,
) -> SimpleNamespace:
    """Transcribe real audio and return what the model received and returned."""
    builder, language, beam_size = decoding_settings
    path = tmp_path / "audio.data"
    path.write_bytes(builder())
    captured = SimpleNamespace(language=language, beam_size=beam_size)

    def transcribe(audio: object, **kwargs: object) -> object:
        captured.audio = audio
        captured.kwargs = kwargs
        return iter([SimpleNamespace(text=" decoded audio ")]), SimpleNamespace(
            language=language,
            duration=0.25,
        )

    recording_model = SimpleNamespace(transcribe=transcribe)

    configured_model_holder = loaded_model_holder(recording_model)
    configured_settings = Settings(
        WHISPER_LANGUAGE=language, WHISPER_BEAM_SIZE=beam_size
    )

    captured.result = asyncio.run(
        transcription_service.transcribe_file(
            path,
            configured_model_holder=configured_model_holder,
            configured_settings=configured_settings,
            queue=_test_queue(),
        )
    )
    return captured


def test_transcribe_file_passes_decoded_mono_float32_audio(
    decoded_run: SimpleNamespace,
) -> None:
    audio = decoded_run.audio
    actual = (audio.size > 0, audio.ndim, str(audio.dtype))
    expected = (True, 1, "float32")
    assert actual == expected, "the model did not get decoded mono float32 audio"


def test_transcribe_file_decodes_real_audio_and_passes_whisper_settings(
    decoded_run: SimpleNamespace,
) -> None:
    expected_kwargs = {
        "language": decoded_run.language,
        "beam_size": decoded_run.beam_size,
        "vad_filter": True,
    }
    assert decoded_run.kwargs == expected_kwargs, "Whisper settings were not passed"


def test_transcribe_file_returns_stripped_text_and_detected_language(
    decoded_run: SimpleNamespace,
) -> None:
    actual = (decoded_run.result["text"], decoded_run.result["language"])
    expected = ("decoded audio", decoded_run.language)
    assert actual == expected, "the result has the wrong text or language"


def test_transcribe_file_asks_whisper_to_detect_the_language_for_auto(
    tmp_path: Path,
) -> None:
    path = tmp_path / "speech.wav"
    path.write_bytes(create_wav())
    captured: dict[str, object] = {}

    def transcribe(_audio: object, **kwargs: object) -> object:
        captured.update(kwargs)
        return iter([]), SimpleNamespace(language="kk", duration=0.75)

    configured_model_holder = loaded_model_holder(
        SimpleNamespace(transcribe=transcribe)
    )
    configured_settings = Settings(WHISPER_LANGUAGE="auto")

    asyncio.run(
        transcription_service.transcribe_file(
            path,
            configured_model_holder=configured_model_holder,
            configured_settings=configured_settings,
            queue=_test_queue(),
        )
    )

    assert captured["language"] is None, "auto did not ask Whisper to detect"


@pytest.mark.parametrize(
    "audio_data",
    [
        pytest.param(b"", id="zero-length-file"),
        pytest.param(_empty_wav(), id="empty-wav"),
        pytest.param(b"not an audio container", id="corrupt-file"),
        pytest.param(_wrong_codec_wav(), id="wrong-codec"),
        pytest.param(create_ocr_image(), id="image-without-audio"),
        pytest.param(create_silent_video(), id="video-without-audio"),
    ],
)
def test_transcribe_file_rejects_invalid_audio(
    audio_data: object, tmp_path: Path
) -> None:
    path = tmp_path / "invalid.audio"
    path.write_bytes(audio_data)
    configured_model_holder = loaded_model_holder(FakeWhisperModel())

    with pytest.raises(InvalidAudioError) as error:
        asyncio.run(
            transcription_service.transcribe_file(
                path,
                configured_model_holder=configured_model_holder,
                configured_settings=Settings(),
                queue=_test_queue(),
            )
        )

    expected_code = "invalid_audio"
    assert error.value.code == expected_code, "invalid audio was not rejected"


def test_transcribe_file_rejects_a_list_that_points_to_other_files(
    tmp_path: Path,
) -> None:
    (tmp_path / "other.ogg").write_bytes(create_ogg_opus())
    path = tmp_path / "voice.ogg"
    path.write_text("ffconcat version 1.0\nfile 'other.ogg'\n")
    configured_model_holder = loaded_model_holder(FakeWhisperModel())

    with pytest.raises(InvalidAudioError) as error:
        asyncio.run(
            transcription_service.transcribe_file(
                path,
                configured_model_holder=configured_model_holder,
                configured_settings=Settings(),
                queue=_test_queue(),
            )
        )

    expected_code = "invalid_audio"
    assert error.value.code == expected_code, "a concat list was decoded"


def test_transcribe_file_rejects_audio_over_decoded_duration(tmp_path: Path) -> None:
    path = tmp_path / "long.wav"
    path.write_bytes(create_wav())
    configured_model_holder = loaded_model_holder(FakeWhisperModel())
    configured_settings = Settings(MAX_AUDIO_DURATION=0.1)

    with pytest.raises(AudioTooLongError) as error:
        asyncio.run(
            transcription_service.transcribe_file(
                path,
                configured_model_holder=configured_model_holder,
                configured_settings=configured_settings,
                queue=_test_queue(),
            )
        )

    expected_public_message = (
        "Аудио слишком длинное. Максимальная длительность: 0.1 \u0441."
    )
    assert error.value.public_message == expected_public_message, (
        "the decoded duration limit was not reported"
    )


def test_transcribe_file_reports_deadline_exceeded_for_slow_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "slow.wav"
    path.write_bytes(create_wav())
    called = threading.Event()
    clock = FakeMonotonicClock()

    def transcribe(_audio: object, **_kwargs: object) -> object:
        called.set()
        clock.advance(0.2)
        return iter([]), SimpleNamespace(language="ru", duration=0.25)

    slow_model = SimpleNamespace(transcribe=transcribe)

    configured_model_holder = loaded_model_holder(slow_model)
    configured_settings = Settings(WHISPER_TIMEOUT=0.1)
    monkeypatch.setattr(deadline_module, "time", clock)

    with pytest.raises(TranscriptionTimeoutError):
        asyncio.run(
            transcription_service.transcribe_file(
                path,
                configured_model_holder=configured_model_holder,
                configured_settings=configured_settings,
                queue=_test_queue(),
            )
        )

    assert called.is_set(), "the model was not called before the deadline"


def test_transcriptions_respect_the_concurrency_semaphore(tmp_path: Path) -> None:
    queue = _test_queue(max_waiting=1)
    started = threading.Event()
    release = threading.Event()
    calls: list[str] = []

    def transcribe(_path: object, **_kwargs: object) -> object:
        calls.append("started")
        started.set()
        release.wait(timeout=5)
        return iter([]), SimpleNamespace(language="ru", duration=1)

    blocking_model = SimpleNamespace(transcribe=transcribe)

    configured_model_holder = loaded_model_holder(blocking_model)
    paths = [tmp_path / "one.ogg", tmp_path / "two.ogg"]
    for path in paths:
        path.write_bytes(create_wav())

    async def run_both() -> bool:
        tasks = [
            asyncio.create_task(
                transcription_service.transcribe_file(
                    path,
                    configured_model_holder=configured_model_holder,
                    configured_settings=Settings(),
                    queue=queue,
                )
            )
            for path in paths
        ]
        await asyncio.to_thread(started.wait, 5)
        for _ in tasks:
            await asyncio.sleep(0)
        full_while_first_runs = queue.is_full()
        release.set()
        await asyncio.gather(*tasks)
        return full_while_first_runs

    full_while_first_runs = asyncio.run(run_both())
    assert full_while_first_runs is True, (
        "the second transcription must wait for the first one's slot"
    )


def test_cancelled_transcription_waits_for_worker_even_when_cancelled_twice(
    tmp_path: Path,
) -> None:
    path = tmp_path / "audio.wav"
    path.write_bytes(create_wav())
    started = threading.Event()
    release = threading.Event()

    def transcribe(_audio: object, **_kwargs: object) -> object:
        started.set()
        release.wait(timeout=5)
        return [], SimpleNamespace(language="ru", duration=0.25)

    slow_model = SimpleNamespace(transcribe=transcribe)

    configured_model_holder = loaded_model_holder(slow_model)

    async def cancel_transcription() -> object:
        task = asyncio.create_task(
            transcription_service.transcribe_file(
                path,
                configured_model_holder=configured_model_holder,
                configured_settings=Settings(),
                queue=_test_queue(),
            )
        )
        started_in_time = await asyncio.to_thread(started.wait, 2)
        task.cancel()
        await asyncio.sleep(0)
        waiting_after_cancel = not task.done()
        task.cancel()
        await asyncio.sleep(0)
        waiting_after_second_cancel = not task.done()
        release.set()

        with pytest.raises(asyncio.CancelledError):
            await task

        return (
            started_in_time,
            waiting_after_cancel,
            waiting_after_second_cancel,
        )

    expected = (True, True, True)
    assert asyncio.run(cancel_transcription()) == expected, (
        "a cancelled transcription stopped waiting for its worker"
    )
