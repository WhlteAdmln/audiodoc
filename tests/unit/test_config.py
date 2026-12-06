# Copyright (c) 2026 Nikolai Zelensky
"""Environment readers and application settings validation."""

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import FrozenInstanceError, is_dataclass
from pathlib import Path

import pytest

from audiodoc.config import (
    ConfigError,
    Settings,
    get_settings,
    key_names,
    load_engines,
    load_server_address,
    load_settings,
    reset_settings_cache,
)
from audiodoc.document_engine.config import DocumentConfig
from audiodoc.env_readers import (
    get_bool,
    get_int,
    load_env_file,
)
from audiodoc.transcription_engine.config import (
    ModelConfig,
    TranscriptionConfig,
    TranscriptionLimits,
)
from tests.support.config_import import loaded_extractor_libraries
from tests.support.settings_cache import fixture_fresh_settings_cache

__all__ = ["fixture_fresh_settings_cache"]

INTEGER_SETTINGS = [
    "WHISPER_CPU_THREADS",
    "WHISPER_BEAM_SIZE",
    "WHISPER_TIMEOUT",
    "MAX_AUDIO_SIZE",
    "MAX_AUDIO_DURATION",
    "MAX_CONCURRENT_TRANSCRIPTIONS",
    "MAX_WAITING_DOCUMENTS",
    "MAX_WAITING_TRANSCRIPTIONS",
]


def _clear_environment(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    for name in names:
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)


@pytest.mark.parametrize("raw", [" YES ", "1", "True", "on"])
def test_get_bool_reads_true_spellings_from_the_process_environment(
    monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    monkeypatch.setenv("BOOL_SETTING", raw)

    value = get_bool("BOOL_SETTING")

    assert value is True, f"{raw!r} was not read as true"


@pytest.mark.parametrize("raw", ["off", "0", " FALSE", "No"])
def test_get_bool_reads_false_spellings_over_a_true_default(raw: str) -> None:
    environ = {"FLAG_X": raw}

    value = get_bool("FLAG_X", default=True, environ=environ)

    assert value is False, f"{raw!r} was not read as false"


@pytest.mark.parametrize("environ", [{}, {"TOGGLE_Q": "  \t"}])
def test_get_bool_returns_the_default_for_a_missing_or_blank_value(
    environ: dict[str, str],
) -> None:
    value = get_bool("TOGGLE_Q", default=True, environ=environ)

    assert value is True, "a missing or blank boolean ignored the default"


@pytest.mark.parametrize("raw", ["sometimes", "yes\x00", "true!", "2", "y"])
def test_get_bool_rejects_an_unknown_spelling(raw: str) -> None:
    environ = {"BOOL_SETTING": raw}

    with pytest.raises(ValueError, match=r".") as caught:
        get_bool("BOOL_SETTING", environ=environ)

    expected = f"Setting BOOL_SETTING must be true or false. Got: {raw!r}"
    assert str(caught.value) == expected, "an unknown boolean was not rejected"


def test_get_int_returns_the_default_for_a_missing_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("INT_SETTING", raising=False)
    expected = 6

    value = get_int("INT_SETTING", "6")

    assert value == expected, "a missing integer ignored the default"


def test_get_int_reads_the_process_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INT_SETTING", "12")
    expected = 12

    value = get_int("INT_SETTING", "6")

    assert value == expected, "the integer from the environment was not read"


def test_get_int_rejects_a_value_below_the_minimum(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INT_SETTING", "12")

    with pytest.raises(ValueError, match=r".") as caught:
        get_int("INT_SETTING", "6", minimum=13)

    expected = "Setting INT_SETTING must be at least 13. Got: 12"
    assert str(caught.value) == expected, "a too small integer was accepted"


@pytest.mark.parametrize("raw", ["seven", "2.5", "", "0x10", "9" * 5000])
def test_get_int_rejects_a_value_that_is_not_an_integer(raw: str) -> None:
    environ = {"LIMIT_N": raw}

    with pytest.raises(ValueError, match=r".") as caught:
        get_int("LIMIT_N", "3", environ=environ)

    expected = f"Setting LIMIT_N must be an integer. Got: {raw!r}"
    assert str(caught.value) == expected, "a non-integer was accepted"


def test_load_settings_normalizes_a_valid_log_level() -> None:
    environ = {"LOG_LEVEL": " warning "}
    expected = "WARNING"

    value = load_settings(environ).LOG_LEVEL

    assert value == expected, "a valid log level was not normalized"


def test_load_settings_reads_info_from_a_blank_log_level() -> None:
    environ = {"LOG_LEVEL": "  "}
    expected = "INFO"

    value = load_settings(environ).LOG_LEVEL

    assert value == expected, "a blank log level did not mean the default"


def test_load_settings_rejects_an_invalid_log_level() -> None:
    environ = {"LOG_LEVEL": "trace"}

    with pytest.raises(ConfigError, match=r"LOG_LEVEL") as caught:
        load_settings(environ)

    expected = (
        "Setting LOG_LEVEL must be one of DEBUG, INFO, WARNING, ERROR, CRITICAL."
        " Got: 'trace'"
    )
    assert caught.value.errors == (expected,), "an invalid log level was accepted"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("AUDIODOC_PORT", "0"),
        ("AUDIODOC_PORT", "70000"),
        ("AUDIODOC_PORT", "http"),
        ("AUDIODOC_HOST", "10.8.0.1 10.8.0.2"),
    ],
)
def test_load_server_address_rejects_an_invalid_value(name: str, value: str) -> None:
    environ = {name: value}

    with pytest.raises(ConfigError, match=r".") as caught:
        load_server_address(environ)

    assert name in caught.value.errors[0], f"invalid {name} was accepted"


def test_load_server_address_reads_the_configured_host_and_port() -> None:
    environ = {"AUDIODOC_HOST": " 10.8.0.9 ", "AUDIODOC_PORT": "8443"}
    expected = ("10.8.0.9", 8443)

    address = load_server_address(environ)

    assert address == expected, "the configured bind address was not read"


def test_load_server_address_defaults_to_loopback_and_port_8000() -> None:
    environ = {"AUDIODOC_HOST": ""}
    expected = ("127.0.0.1", 8000)

    address = load_server_address(environ)

    assert address == expected, "the default bind address changed"


def test_load_settings_uses_the_supplied_environment_and_normalizes_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WHISPER_MODEL_SIZE", "global-value")
    environ = {
        "WHISPER_MODEL_SIZE": "large",
        "WHISPER_CPU_THREADS": "8",
        "WHISPER_DEVICE": " CUDA ",
        "WHISPER_COMPUTE_TYPE": " float16 ",
        "WHISPER_MODEL_PATH": " /models/whisper ",
        "WHISPER_OFFLINE": "yes",
        "AUDIODOC_AUDIO_KEY": " whisper-key ",
        "AUDIODOC_DOCUMENT_KEY": " document-key ",
    }
    expected = ("large", 8, "cuda", "float16", "/models/whisper", True)
    expected += ("whisper-key", "document-key")

    loaded = load_settings(environ)

    actual = (
        loaded.WHISPER_MODEL_SIZE,
        loaded.WHISPER_CPU_THREADS,
        loaded.WHISPER_DEVICE,
        loaded.WHISPER_COMPUTE_TYPE,
        loaded.WHISPER_MODEL_PATH,
        loaded.WHISPER_OFFLINE,
        loaded.AUDIODOC_AUDIO_KEY,
        loaded.AUDIODOC_DOCUMENT_KEY,
    )
    assert actual == expected, "supplied settings were not read or normalized"


def test_load_settings_uses_the_default_audio_size_limit() -> None:
    expected = 25 * 1024 * 1024

    loaded = load_settings({})

    actual = loaded.MAX_AUDIO_SIZE

    assert actual == expected, "the default audio limit changed"


@pytest.mark.parametrize("raw", ["   ", "\t\n"])
def test_load_settings_reads_a_blank_api_key_as_empty(raw: str) -> None:
    environ = {"AUDIODOC_AUDIO_KEY": raw, "AUDIODOC_DOCUMENT_KEY": raw}
    expected = ("", "")

    loaded = load_settings(environ)

    actual = (loaded.AUDIODOC_AUDIO_KEY, loaded.AUDIODOC_DOCUMENT_KEY)
    assert actual == expected, "a whitespace-only API key was kept"


def test_load_settings_keeps_inner_characters_of_an_api_key() -> None:
    key = " k3y with spacesé;'\"-- "
    expected = "k3y with spacesé;'\"--"

    loaded = load_settings({"AUDIODOC_DOCUMENT_KEY": key})

    actual = loaded.AUDIODOC_DOCUMENT_KEY

    assert actual == expected, "the API key was altered"


@pytest.mark.parametrize("name", INTEGER_SETTINGS)
@pytest.mark.parametrize("raw", ["not-an-integer", "2.5", "", "9" * 5000])
def test_load_settings_rejects_each_invalid_integer(name: str, raw: str) -> None:
    environ = {name: raw}

    with pytest.raises(ConfigError, match=r".") as caught:
        load_settings(environ)

    expected = (f"Setting {name} must be an integer. Got: {raw!r}",)
    assert caught.value.errors == expected, f"{name}={raw[:20]!r} was accepted"


@pytest.mark.parametrize("name", INTEGER_SETTINGS)
@pytest.mark.parametrize("raw", ["0", "-1", "-99999999999999999999"])
def test_load_settings_rejects_each_integer_below_minimum(name: str, raw: str) -> None:
    environ = {name: raw}

    with pytest.raises(ConfigError, match=r".") as caught:
        load_settings(environ)

    expected = (f"Setting {name} must be at least 1. Got: {raw}",)
    assert caught.value.errors == expected, f"{name}={raw} was accepted"


@pytest.mark.parametrize(
    "name",
    ["WHISPER_OFFLINE", "ENABLE_DOCS", "ALLOW_UNAUTHENTICATED"],
)
@pytest.mark.parametrize("raw", ["sometimes", "true\x00", "yes please"])
def test_load_settings_rejects_each_invalid_boolean(name: str, raw: str) -> None:
    environ = {name: raw}

    with pytest.raises(ConfigError, match=r".") as caught:
        load_settings(environ)

    expected = (f"Setting {name} must be true or false. Got: {raw!r}",)
    assert caught.value.errors == expected, f"{name}={raw!r} was accepted"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(" EN", "en"), ("de\t", "de"), ("Auto ", "auto"), ("haw", "haw")],
)
def test_load_settings_normalizes_a_whisper_language(raw: str, expected: str) -> None:
    environ = {"WHISPER_LANGUAGE": raw}

    loaded = load_settings(environ)

    actual = loaded.WHISPER_LANGUAGE

    assert actual == expected, f"{raw!r} was not normalized"


@pytest.mark.parametrize("raw", ["", "  ", "xx", "russian", "r u", "ru,en"])
def test_load_settings_rejects_an_unsupported_whisper_language(raw: str) -> None:
    environ = {"WHISPER_LANGUAGE": raw}

    with pytest.raises(ConfigError, match=r".") as caught:
        load_settings(environ)

    message = (
        "Setting WHISPER_LANGUAGE must be a Whisper language code or 'auto'."
        f" Got: {raw!r}"
    )
    expected = (message,)
    assert caught.value.errors == expected, f"WHISPER_LANGUAGE={raw!r} was accepted"


def test_load_settings_collects_all_errors() -> None:
    environ = {
        "WHISPER_CPU_THREADS": "invalid",
        "WHISPER_OFFLINE": "sometimes",
        "MAX_AUDIO_SIZE": "0",
    }
    expected = ["WHISPER_CPU_THREADS", "WHISPER_OFFLINE", "MAX_AUDIO_SIZE"]

    with pytest.raises(ConfigError, match=r".") as caught:
        load_settings(environ)

    names = [error.split()[1] for error in caught.value.errors]
    assert names == expected, "not every invalid setting was reported"


def test_config_error_message_lists_every_error() -> None:
    errors = ["Setting A_1 is wrong.", "Setting B_2 is worse."]
    expected = "Invalid configuration:\nSetting A_1 is wrong.\nSetting B_2 is worse."

    message = str(ConfigError(errors))

    assert message == expected, "the configuration error message lost an error"


def test_load_settings_resolves_a_relative_temp_dir_against_home(
    tmp_path: Path,
) -> None:
    home = tmp_path / "home"
    environ = {"AUDIODOC_HOME": str(home), "BACKEND_TEMP_DIR": "cache/audio"}
    expected = str(home / "cache" / "audio")

    loaded = load_settings(environ)

    actual = loaded.TEMP_DIR

    assert actual == expected, "the relative temp dir was not resolved"


def test_load_settings_resolves_a_relative_model_path_against_home(
    tmp_path: Path,
) -> None:
    home = tmp_path / "base"
    environ = {"AUDIODOC_HOME": str(home), "WHISPER_MODEL_PATH": "models/small"}
    expected = str(home / "models" / "small")

    loaded = load_settings(environ)

    actual = loaded.WHISPER_MODEL_PATH

    assert actual == expected, "the model path was not resolved"


def test_load_settings_keeps_an_absolute_temp_dir(tmp_path: Path) -> None:
    absolute = tmp_path / "elsewhere" / "spool"
    environ = {"AUDIODOC_HOME": str(tmp_path / "h"), "BACKEND_TEMP_DIR": str(absolute)}
    expected = str(absolute)

    loaded = load_settings(environ)

    actual = loaded.TEMP_DIR

    assert actual == expected, "an absolute temp dir was moved under home"


@pytest.mark.parametrize("temp_dir", [None, "  "])
def test_load_settings_defaults_temp_dir_to_home_tmp(
    tmp_path: Path, temp_dir: str | None
) -> None:
    home = tmp_path / "app-home"
    environ = {"AUDIODOC_HOME": str(home)}
    if temp_dir is not None:
        environ["BACKEND_TEMP_DIR"] = temp_dir
    expected = str(home / "tmp")

    loaded = load_settings(environ)

    actual = loaded.TEMP_DIR

    assert actual == expected, "the default temp dir is not home/tmp"


def test_settings_builds_the_transcription_config(tmp_path: Path) -> None:
    temp_dir = tmp_path / "аудио 5"
    configured = Settings(
        WHISPER_MODEL_SIZE="medium",
        WHISPER_MODEL_PATH="/srv/models/medium-ct2",
        WHISPER_DEVICE="cuda",
        WHISPER_COMPUTE_TYPE="float16",
        WHISPER_CPU_THREADS=3,
        WHISPER_OFFLINE=True,
        WHISPER_LANGUAGE="kk",
        WHISPER_BEAM_SIZE=2,
        WHISPER_TIMEOUT=95,
        TEMP_DIR=str(temp_dir),
        MAX_AUDIO_SIZE=7340,
        MAX_AUDIO_DURATION=125,
        MAX_CONCURRENT_TRANSCRIPTIONS=2,
        MAX_WAITING_TRANSCRIPTIONS=9,
        AUDIODOC_AUDIO_KEY="aud-Q7,aud-R8",
    )
    expected = TranscriptionConfig(
        model=ModelConfig(
            size="medium",
            path="/srv/models/medium-ct2",
            device="cuda",
            compute_type="float16",
            cpu_threads=3,
            offline=True,
        ),
        limits=TranscriptionLimits(
            max_size=7340,
            max_duration=125,
            timeout=95,
            max_concurrent=2,
            max_waiting=9,
        ),
        language="kk",
        beam_size=2,
        temp_dir=temp_dir,
        key="aud-Q7,aud-R8",
    )
    assert configured.transcription() == expected, (
        "the transcription config does not match the settings"
    )


def test_settings_builds_the_document_config() -> None:
    configured = Settings(MAX_WAITING_DOCUMENTS=11, AUDIODOC_DOCUMENT_KEY="doc-Zx3")
    expected = DocumentConfig(max_waiting=11, key="doc-Zx3")
    assert configured.document() == expected, (
        "the document config does not match the settings"
    )


def test_transcription_config_uses_home_tmp_for_a_blank_temp_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "дом аудио"
    monkeypatch.setenv("AUDIODOC_HOME", str(home))
    configured = Settings(TEMP_DIR="  \t ")
    expected = home / "tmp"
    assert configured.transcription().temp_dir == expected, (
        "a blank temp dir did not fall back to the default"
    )


def test_transcription_config_resolves_a_relative_temp_dir_under_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home-7"
    monkeypatch.setenv("AUDIODOC_HOME", str(home))
    configured = Settings(TEMP_DIR="cache/../audio tmp")
    expected = home / "cache/../audio tmp"
    assert configured.transcription().temp_dir == expected, (
        "a relative temp dir did not sit under home"
    )


def test_transcription_config_expands_a_temp_dir_in_the_user_home() -> None:
    configured = Settings(TEMP_DIR="~/audiodoc-private")
    expected = Path("~/audiodoc-private").expanduser()
    assert configured.transcription().temp_dir == expected, (
        "a leading tilde was not expanded"
    )


def test_settings_is_a_slotted_dataclass() -> None:
    expected = (True, True)

    actual = (is_dataclass(Settings), hasattr(Settings, "__slots__"))

    assert actual == expected, "Settings is not a slotted dataclass"


def test_settings_rejects_attribute_assignment() -> None:
    field_name = "WHISPER_MODEL_SIZE"

    with pytest.raises(FrozenInstanceError, match=r".") as caught:
        setattr(Settings(), field_name, "large")

    expected = f"cannot assign to field {field_name!r}"
    assert str(caught.value) == expected, "Settings is not frozen"


@pytest.mark.usefixtures("fresh_settings_cache")
def test_get_settings_keeps_the_cached_value_after_an_environment_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WHISPER_MODEL_SIZE", "first")
    expected = ("first", "first")
    cached = get_settings().WHISPER_MODEL_SIZE
    monkeypatch.setenv("WHISPER_MODEL_SIZE", "second")

    actual = (cached, get_settings().WHISPER_MODEL_SIZE)

    assert actual == expected, "the settings were not cached"


@pytest.mark.usefixtures("fresh_settings_cache")
def test_reset_settings_cache_reloads_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WHISPER_MODEL_SIZE", "medium")
    _ = get_settings().WHISPER_MODEL_SIZE
    monkeypatch.setenv("WHISPER_MODEL_SIZE", "tiny")
    expected = "tiny"

    reset_settings_cache()

    actual = get_settings().WHISPER_MODEL_SIZE
    assert actual == expected, "the cache was not reset"


def test_load_env_file_prefers_home_env_over_working_directory_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    home = tmp_path / "home"
    working_dir = tmp_path / "working"
    home.mkdir()
    working_dir.mkdir()
    (home / ".env").write_text("AD_PROBE_ORDER=from-home\n", encoding="utf-8")
    (working_dir / ".env").write_text("AD_PROBE_ORDER=from-cwd\n", encoding="utf-8")
    _clear_environment(monkeypatch, "AD_PROBE_ORDER")
    monkeypatch.setenv("AUDIODOC_HOME", str(home))
    monkeypatch.chdir(working_dir)
    expected = "from-home"

    load_env_file()

    assert os.environ.get("AD_PROBE_ORDER") == expected, "home .env lost"


def test_load_env_file_reads_the_working_directory_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    working_dir = tmp_path / "cwd"
    working_dir.mkdir()
    (working_dir / ".env").write_text("AD_PROBE_CWD=seen-7\n", encoding="utf-8")
    _clear_environment(monkeypatch, "AD_PROBE_CWD")
    monkeypatch.setenv("AUDIODOC_HOME", str(tmp_path / "missing-home"))
    monkeypatch.chdir(working_dir)
    expected = "seen-7"

    load_env_file()

    assert os.environ.get("AD_PROBE_CWD") == expected, "cwd .env was not read"


def test_load_env_file_does_not_override_an_existing_variable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    home = tmp_path / "h0me"
    home.mkdir()
    (home / ".env").write_text("AD_PROBE_KEEP=from-file\n", encoding="utf-8")
    monkeypatch.setenv("AD_PROBE_KEEP", "from-process")
    monkeypatch.setenv("AUDIODOC_HOME", str(home))
    monkeypatch.chdir(tmp_path)
    expected = "from-process"

    load_env_file()

    assert os.environ.get("AD_PROBE_KEEP") == expected, "a variable was overridden"


def test_load_env_file_reads_the_explicit_file_before_the_home_it_configures(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    home = tmp_path / "configured-home"
    working_dir = tmp_path / "working"
    home.mkdir()
    working_dir.mkdir()
    env_file = tmp_path / "custom.env"
    env_file.write_text(
        f"AUDIODOC_HOME={home}\nAD_PROBE_FIRST=explicit\n", encoding="utf-8"
    )
    (home / ".env").write_text(
        "AD_PROBE_FIRST=home\nAD_PROBE_HOME=read\n", encoding="utf-8"
    )
    _clear_environment(monkeypatch, "AUDIODOC_HOME", "AD_PROBE_FIRST", "AD_PROBE_HOME")
    monkeypatch.chdir(working_dir)
    expected = ("explicit", "read")

    load_env_file(env_file)

    actual = (os.environ.get("AD_PROBE_FIRST"), os.environ.get("AD_PROBE_HOME"))
    assert actual == expected, "the explicit file or its home .env was not read"


def test_load_settings_runs_both_engines_by_default() -> None:
    environ: dict[str, str] = {}

    engines = load_settings(environ).AUDIODOC_ENGINES

    expected = ("transcription", "document")
    assert engines == expected, "the default does not run both engines"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" Document ", ("document",)),
        ("document,transcription", ("document", "transcription")),
        ("transcription,, ", ("transcription",)),
    ],
)
def test_load_settings_reads_the_enabled_engines(
    raw: str, expected: tuple[str, ...]
) -> None:
    environ = {"AUDIODOC_ENGINES": raw}

    engines = load_settings(environ).AUDIODOC_ENGINES

    assert engines == expected, f"AUDIODOC_ENGINES={raw!r} was misread"


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (
            "",
            (
                "Setting AUDIODOC_ENGINES must list at least one of transcription,"
                " document. Got: ''"
            ),
        ),
        (
            " , ",
            (
                "Setting AUDIODOC_ENGINES must list at least one of transcription,"
                " document. Got: ' , '"
            ),
        ),
        (
            "audio",
            (
                "Setting AUDIODOC_ENGINES must list only transcription, document."
                " Got: 'audio'"
            ),
        ),
        (
            "document,ocr",
            (
                "Setting AUDIODOC_ENGINES must list only transcription, document."
                " Got: 'document,ocr'"
            ),
        ),
        (
            "document, Document",
            (
                "Setting AUDIODOC_ENGINES must not list an engine twice."
                " Got: 'document, Document'"
            ),
        ),
    ],
)
def test_load_settings_rejects_an_invalid_engine_list(raw: str, message: str) -> None:
    environ = {"AUDIODOC_ENGINES": raw}

    with pytest.raises(ConfigError, match=r"AUDIODOC_ENGINES") as caught:
        load_settings(environ)

    assert caught.value.errors == (message,), f"AUDIODOC_ENGINES={raw!r} was accepted"


def test_load_engines_reads_the_engines_beside_an_invalid_setting() -> None:
    environ = {"AUDIODOC_ENGINES": "transcription", "WHISPER_CPU_THREADS": "many"}

    engines = load_engines(environ)

    expected = ("transcription",)
    assert engines == expected, "an invalid other setting hid the engines"


def test_load_engines_rejects_an_unknown_engine() -> None:
    environ = {"AUDIODOC_ENGINES": "transcription,video"}

    with pytest.raises(ConfigError, match=r"AUDIODOC_ENGINES") as caught:
        load_engines(environ)

    expected = (
        (
            "Setting AUDIODOC_ENGINES must list only transcription, document."
            " Got: 'transcription,video'"
        ),
    )
    assert caught.value.errors == expected, "an unknown engine was accepted"


@pytest.mark.parametrize(
    ("engines", "expected"),
    [
        (("document",), ("AUDIODOC_DOCUMENT_KEY",)),
        (
            ("document", "transcription"),
            ("AUDIODOC_AUDIO_KEY", "AUDIODOC_DOCUMENT_KEY"),
        ),
    ],
)
def test_key_names_lists_the_keys_of_the_given_engines(
    engines: tuple[str, ...], expected: tuple[str, ...]
) -> None:
    names = key_names(engines)

    assert names == expected, f"the key names of {engines} are wrong"


def test_importing_the_config_leaves_the_extractor_libraries_unloaded() -> None:
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=1, mp_context=context) as pool:
        loaded = pool.submit(loaded_extractor_libraries).result(timeout=60)
    expected_empty: list[str] = []
    assert loaded == expected_empty, (
        "importing audiodoc.config loaded extractor libraries"
    )
