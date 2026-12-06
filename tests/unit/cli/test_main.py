# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the command dispatcher."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from audiodoc.cli import main


@pytest.fixture(name="download_directories")
def fixture_download_directories(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> list[str]:
    """Point AUDIODOC_HOME into tmp_path and record where models are downloaded."""
    monkeypatch.setenv("AUDIODOC_HOME", str(tmp_path / "дом"))
    directories: list[str] = []

    def fake_download_model(_name: str, *, output_dir: str, revision: str) -> str:
        directories.append(output_dir)
        return revision

    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda _name: SimpleNamespace(download_model=fake_download_model),
    )
    return directories


def test_exits_with_usage_error_when_command_is_missing() -> None:
    arguments: list[str] = []

    with pytest.raises(SystemExit) as error:
        main(arguments)

    expected_code = 2
    assert error.value.code == expected_code, "a missing command must be a usage error"


def test_downloads_a_model_into_the_home_models_directory(
    download_directories: list[str], tmp_path: Path
) -> None:
    main(["model", "download", "--name", "small.en"])

    expected = [str(tmp_path / "дом" / "models" / "small.en")]
    assert download_directories == expected, (
        "the model was not downloaded into the models directory of the home"
    )
