# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the pair command."""

from pathlib import Path

import pytest
from dotenv import dotenv_values

from audiodoc import cli


def test_pair_prints_labeled_connection_values_from_env_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("AUDIODOC_HOME", str(home))
    init_code = cli.main(["init"])
    capsys.readouterr()
    values = dotenv_values(home / ".env")
    monkeypatch.setenv("AUDIODOC_AUDIO_KEY", "environment-audio-key")
    monkeypatch.setenv("AUDIODOC_DOCUMENT_KEY", "environment-document-key")

    pair_code = cli.main(["pair", "--url", "http://10.8.0.1:8000"])

    actual = (init_code, pair_code, capsys.readouterr().out.splitlines())
    expected = (
        0,
        0,
        [
            "Base URL: http://10.8.0.1:8000",
            f"Audio key: {values['AUDIODOC_AUDIO_KEY']}",
            f"Document key: {values['AUDIODOC_DOCUMENT_KEY']}",
        ],
    )
    assert actual == expected, "pair must print the labeled values of the env file"


def test_pair_uses_host_and_port_from_env_when_url_is_omitted(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("AUDIODOC_HOME", str(tmp_path / "home"))
    init_code = cli.main(["init", "--host", "10.8.0.1", "--port", "8123"])
    capsys.readouterr()

    pair_code = cli.main(["pair"])
    lines = capsys.readouterr().out.splitlines()

    actual = (init_code, pair_code, lines[0], len(lines))
    expected = (0, 0, "Base URL: http://10.8.0.1:8123", 3)
    assert actual == expected, "pair must build the URL from the env host and port"


@pytest.mark.parametrize(
    ("host", "port"),
    [("0", "8417"), ("::0", "9031"), ("0:0:0:0:0:0:0:0", "8662"), ("::", "8209")],
)
def test_pair_renders_every_all_interfaces_spelling_as_loopback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    host: str,
    port: str,
) -> None:
    monkeypatch.setenv("AUDIODOC_HOME", str(tmp_path / "home"))
    cli.main(["init", "--host", host, "--port", port])
    capsys.readouterr()

    cli.main(["pair"])

    expected_url = f"Base URL: http://127.0.0.1:{port}"
    assert capsys.readouterr().out.splitlines()[0] == expected_url, "wrong pair URL"


def test_pair_prints_only_the_newest_key_during_a_rotation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    home = tmp_path / "rotating-home"
    home.mkdir()
    env_text = (
        "AUDIODOC_AUDIO_KEY=old-audio-k3y, new-audio-k7y\n"
        "AUDIODOC_DOCUMENT_KEY=retired-doc-x1,older-doc-x2,fresh-doc-x9\n"
    )
    (home / ".env").write_text(env_text, encoding="utf-8")
    monkeypatch.setenv("AUDIODOC_HOME", str(home))

    cli.main(["pair", "--url", "https://audio.internal.example:9443"])

    expected = [
        "Base URL: https://audio.internal.example:9443",
        "Audio key: new-audio-k7y",
        "Document key: fresh-doc-x9",
    ]
    assert capsys.readouterr().out.splitlines() == expected, "pair must print new keys"


def test_pair_rejects_a_key_list_without_keys(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    home = tmp_path / "blank-key-home"
    home.mkdir()
    env_text = "AUDIODOC_AUDIO_KEY= , ,\nAUDIODOC_DOCUMENT_KEY=doc-only-q4\n"
    (home / ".env").write_text(env_text, encoding="utf-8")
    monkeypatch.setenv("AUDIODOC_HOME", str(home))

    with pytest.raises(SystemExit) as exit_info:
        cli.main(["pair"])

    expected_code = 2
    assert exit_info.value.code == expected_code, "pair must reject an empty key list"


def test_pair_prints_only_the_keys_of_the_enabled_engines(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    home = tmp_path / "document-only-home"
    home.mkdir()
    env_text = "AUDIODOC_ENGINES=document\nAUDIODOC_DOCUMENT_KEY=doc-solo-Vb6\n"
    (home / ".env").write_text(env_text, encoding="utf-8")
    monkeypatch.setenv("AUDIODOC_HOME", str(home))

    cli.main(["pair", "--url", "http://10.8.0.4:8100"])

    expected = ["Base URL: http://10.8.0.4:8100", "Document key: doc-solo-Vb6"]
    assert capsys.readouterr().out.splitlines() == expected, (
        "pair printed the key of a disabled engine"
    )


def test_pair_names_the_missing_key_of_the_enabled_engine(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    home = tmp_path / "audio-only-home"
    home.mkdir()
    env_text = "AUDIODOC_ENGINES=transcription\nAUDIODOC_DOCUMENT_KEY=doc-idle-Mn2\n"
    (home / ".env").write_text(env_text, encoding="utf-8")
    monkeypatch.setenv("AUDIODOC_HOME", str(home))

    with pytest.raises(SystemExit):
        cli.main(["pair"])

    expected = "Missing API keys in the audiodoc .env file: AUDIODOC_AUDIO_KEY."
    assert expected in capsys.readouterr().err, "pair did not name the missing key"


def test_pair_rejects_an_unknown_engine(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    home = tmp_path / "video-home"
    home.mkdir()
    env_text = (
        "AUDIODOC_ENGINES=video\n"
        "AUDIODOC_AUDIO_KEY=audio-cam-Tz1\n"
        "AUDIODOC_DOCUMENT_KEY=doc-cam-Hy4\n"
    )
    (home / ".env").write_text(env_text, encoding="utf-8")
    monkeypatch.setenv("AUDIODOC_HOME", str(home))

    with pytest.raises(SystemExit) as exit_info:
        cli.main(["pair"])

    expected_code = 2
    assert exit_info.value.code == expected_code, "pair accepted an unknown engine"
