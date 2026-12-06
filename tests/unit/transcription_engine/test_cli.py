# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the command-line parts of the transcription engine."""

import argparse
import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from audiodoc.transcription_engine.cli import (
    add_init_arguments,
    add_model_arguments,
    env_lines,
    handle_model_command,
)
from audiodoc.transcription_engine.model_revisions import (
    MODEL_REVISIONS,
    InstalledModel,
    read_revision_marker,
    write_revision_marker,
)


def _download(arguments: list[str], models: Path) -> int:
    parser = argparse.ArgumentParser(prog="загрузка")
    add_model_arguments(parser)
    return handle_model_command(parser.parse_args(arguments), parser, models)


def _init_options(arguments: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="настройка")
    add_init_arguments(parser)
    return parser.parse_args(arguments)


@pytest.fixture(name="download_calls")
def fixture_download_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[str, str, str]]:
    """Record calls to the model downloader."""
    calls: list[tuple[str, str, str]] = []

    def fake_download_model(name: str, *, output_dir: str, revision: str) -> str:
        calls.append((name, output_dir, revision))
        return output_dir

    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda _name: SimpleNamespace(download_model=fake_download_model),
    )
    return calls


@pytest.fixture(name="failing_model_directory")
def fixture_failing_model_directory(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Path:
    """Leave a stale marker in a model directory whose download fails."""
    model_directory = tmp_path / "stale-model"
    model_directory.mkdir()
    write_revision_marker(
        model_directory,
        InstalledModel("base.en", "3d3d5dee26484f91867d81cb899cfcf72b96be6c"),
    )

    def failing_download_model(_name: str, **_kwargs: str) -> str:
        message = "the model hub is unreachable"
        raise OSError(message)

    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda _name: SimpleNamespace(download_model=failing_download_model),
    )
    return model_directory


@pytest.mark.usefixtures("download_calls")
def test_model_download_exits_successfully(tmp_path: Path) -> None:
    expected_code = 0
    assert _download(["download"], tmp_path / "модели") == expected_code, (
        "a successful download must exit with code 0"
    )


def test_model_download_uses_the_models_directory_and_pinned_revision(
    download_calls: list[tuple[str, str, str]],
    tmp_path: Path,
) -> None:
    models = tmp_path / "whisper models"
    _download(["download", "--name", "base"], models)

    expected_calls = [("base", str(models / "base"), MODEL_REVISIONS["base"])]
    assert download_calls == expected_calls, (
        "the model must be downloaded at its pinned revision into the models directory"
    )


@pytest.mark.usefixtures("download_calls")
def test_model_download_creates_the_model_directory(tmp_path: Path) -> None:
    models = tmp_path / "каталог"
    _download(["download", "--name", "tiny.en"], models)

    assert (models / "tiny.en").is_dir(), "the model directory must be created"


@pytest.mark.usefixtures("download_calls")
def test_model_download_records_the_pinned_revision(tmp_path: Path) -> None:
    model_directory = tmp_path / "distil-model"
    _download(
        ["download", "--name", "distil-large-v3", "--dir", str(model_directory)],
        tmp_path / "unused",
    )

    expected = InstalledModel("distil-large-v3", MODEL_REVISIONS["distil-large-v3"])
    assert read_revision_marker(model_directory) == expected, (
        "a successful download must record the model name and pinned revision"
    )


def test_model_download_removes_stale_marker_when_download_fails(
    failing_model_directory: Path, tmp_path: Path
) -> None:
    with pytest.raises(OSError, match="unreachable"):
        _download(
            ["download", "--name", "large-v2", "--dir", str(failing_model_directory)],
            tmp_path / "unused",
        )

    assert read_revision_marker(failing_model_directory) is None, (
        "a failed download must not keep the revision of an earlier download"
    )


@pytest.mark.usefixtures("download_calls")
def test_model_download_prints_model_directory(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    models = tmp_path / "models"
    _download(["download", "--name", "medium"], models)

    expected_out = f"Model downloaded to: {models / 'medium'}\n"
    assert capsys.readouterr().out == expected_out, (
        "the command must print where the model was downloaded"
    )


def test_writes_the_whisper_settings_of_the_init_options() -> None:
    options = _init_options(["--model", "base.en", "--device", "cuda"])

    expected = (
        "WHISPER_MODEL_SIZE=base.en",
        "WHISPER_DEVICE=cuda",
        "WHISPER_COMPUTE_TYPE=float16",
        "WHISPER_OFFLINE=false",
    )
    assert env_lines(options) == expected, "init wrote unexpected Whisper settings"


def test_rejects_a_compute_type_with_a_line_break() -> None:
    with pytest.raises(SystemExit) as error:
        _init_options(["--compute-type", "int8\nWHISPER_OFFLINE=true"])

    expected_code = 2
    assert error.value.code == expected_code, "a multi-line compute type was accepted"
