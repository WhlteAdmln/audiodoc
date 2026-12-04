# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the shared environment readers."""

from pathlib import Path

import pytest

from audiodoc.env_readers import (
    DEFAULT_HOST,
    load_env_file,
    read_host,
    resolve_temp_dir,
    split_keys,
)


def test_uses_tmp_in_the_home_without_a_configured_directory() -> None:
    home = Path("/srv/audiodoc-home")
    expected = home / "tmp"
    assert resolve_temp_dir(home, "  ") == expected, "the default directory moved"


def test_resolves_a_relative_temp_directory_against_the_home() -> None:
    home = Path("/var/lib/audiodoc-7")
    expected = home / "spool" / "audio"
    assert resolve_temp_dir(home, " spool/audio ") == expected, "relative path lost"


def test_keeps_an_absolute_temp_directory() -> None:
    home = Path("/opt/audiodoc")
    expected = Path("/mnt/scratch-2")
    assert resolve_temp_dir(home, "/mnt/scratch-2") == expected, "absolute path moved"


@pytest.mark.parametrize("environ", [{}, {"AUDIODOC_HOST": " \t"}])
def test_reads_the_default_host_without_a_configured_one(
    environ: dict[str, str],
) -> None:
    assert read_host(environ) == DEFAULT_HOST, "the default bind address changed"


def test_reads_the_configured_host_without_spaces() -> None:
    environ = {"AUDIODOC_HOST": " 10.8.0.4 "}
    expected = "10.8.0.4"
    assert read_host(environ) == expected, "the configured host was not stripped"


def test_splits_keys_and_drops_blank_parts() -> None:
    value = " audio-A1 ,, doc-ключ-2 , "
    expected = ("audio-A1", "doc-ключ-2")
    assert split_keys(value) == expected, "keys were not split as a list"


def test_rejects_a_missing_explicit_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / "missing-7.env"

    with pytest.raises(FileNotFoundError, match=r".") as caught:
        load_env_file(env_file)

    assert str(env_file) in str(caught.value), "a missing env file was skipped"
