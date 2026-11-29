# Copyright (c) 2026 Nikolai Zelensky
"""Application settings read from the environment."""

import importlib
import os
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from functools import lru_cache
from typing import Any, cast

from audiodoc.env_readers import (
    get_bool,
    get_home_dir,
    get_int,
    resolve_home_path,
)

AUTO_LANGUAGE = "auto"


class ConfigError(ValueError):
    """Raised when one or more environment settings are invalid."""

    def __init__(self, errors: list[str]) -> None:
        """Initialize the error with every invalid setting."""
        self.errors = tuple(errors)
        super().__init__("Invalid configuration:\n" + "\n".join(errors))


@dataclass(frozen=True, slots=True)
class Settings:  # pylint: disable=too-many-instance-attributes  # one field per env var
    """Environment-backed defaults for Whisper, HTTP access, and resource limits."""

    # Whisper model and inference settings.
    WHISPER_MODEL_SIZE: str = "small"
    WHISPER_CPU_THREADS: int = 6
    WHISPER_LANGUAGE: str = "ru"
    WHISPER_BEAM_SIZE: int = 5
    WHISPER_TIMEOUT: int = 180
    WHISPER_DEVICE: str = "cpu"
    WHISPER_COMPUTE_TYPE: str = "int8"
    WHISPER_MODEL_PATH: str = ""
    WHISPER_OFFLINE: bool = False
    ENABLE_DOCS: bool = False
    LOG_LEVEL: str = "INFO"
    TEMP_DIR: str = field(default_factory=lambda: str(get_home_dir() / "tmp"))

    # Authentication and resource limits.
    ALLOW_UNAUTHENTICATED: bool = False
    MAX_AUDIO_SIZE: int = 25 * 1024 * 1024
    MAX_AUDIO_DURATION: int = 600
    MAX_CONCURRENT_TRANSCRIPTIONS: int = 1
    MAX_WAITING_DOCUMENTS: int = 4
    MAX_WAITING_TRANSCRIPTIONS: int = 4

    # Shared API keys.
    AUDIODOC_AUDIO_KEY: str = ""
    AUDIODOC_DOCUMENT_KEY: str = ""


class _EnvironmentReader:
    """Read typed values from an environment mapping and collect invalid ones."""

    def __init__(self, environ: Mapping[str, str]) -> None:
        self.environ = environ
        self.errors: list[str] = []

    def read_str(
        self, name: str, default: str, *, strip: bool = False, lower: bool = False
    ) -> str:
        """Return the string value, optionally stripped or lowercased."""
        value = self.environ.get(name, default)
        if strip:
            value = value.strip()
        return value.lower() if lower else value

    def read_bool(self, name: str, *, default: bool) -> bool:
        """Return the boolean value, or the default after recording an error."""
        try:
            return get_bool(name, default=default, environ=self.environ)
        except ValueError as error:
            self.errors.append(str(error))
            return default

    def read_int(self, name: str, default: int) -> int:
        """Return the integer value, or the default after recording an error."""
        try:
            return get_int(name, str(default), environ=self.environ)
        except ValueError as error:
            self.errors.append(str(error))
            return default

    def read_whisper_language(self, name: str, default: str) -> str:
        """Return a Whisper language code or the automatic detection value."""
        value = self.read_str(name, default, strip=True, lower=True)
        if value == AUTO_LANGUAGE or value in _whisper_language_codes():
            return value
        self.errors.append(
            f"Setting {name} must be a Whisper language code or {AUTO_LANGUAGE!r}."
            f" Got: {self.environ.get(name, default)!r}"
        )
        return default


@lru_cache(maxsize=1)
def _whisper_language_codes() -> frozenset[str]:
    """Return the language codes that faster-whisper accepts."""
    tokenizer = importlib.import_module("faster_whisper.tokenizer")
    # pylint: disable-next=protected-access  # faster-whisper has no public list
    return frozenset(tokenizer._LANGUAGE_CODES)  # noqa: SLF001  # no public list


def load_settings(environ: Mapping[str, str]) -> Settings:
    """Build settings from an environment mapping and collect validation errors."""
    reader = _EnvironmentReader(environ)
    read_str, read_bool, read_int = reader.read_str, reader.read_bool, reader.read_int
    read_whisper_language = reader.read_whisper_language
    home = get_home_dir(environ)
    defaults = Settings(TEMP_DIR=str(home / "tmp"))

    model_path = read_str("WHISPER_MODEL_PATH", defaults.WHISPER_MODEL_PATH, strip=True)
    if model_path:
        model_path = str(resolve_home_path(model_path, home))

    temp_dir = read_str("BACKEND_TEMP_DIR", defaults.TEMP_DIR, strip=True)
    temp_dir = str(resolve_home_path(temp_dir, home)) if temp_dir else defaults.TEMP_DIR

    result = Settings(
        WHISPER_MODEL_SIZE=read_str("WHISPER_MODEL_SIZE", defaults.WHISPER_MODEL_SIZE),
        WHISPER_CPU_THREADS=read_int(
            "WHISPER_CPU_THREADS", defaults.WHISPER_CPU_THREADS
        ),
        WHISPER_LANGUAGE=read_whisper_language(
            "WHISPER_LANGUAGE", defaults.WHISPER_LANGUAGE
        ),
        WHISPER_BEAM_SIZE=read_int("WHISPER_BEAM_SIZE", defaults.WHISPER_BEAM_SIZE),
        WHISPER_TIMEOUT=read_int("WHISPER_TIMEOUT", defaults.WHISPER_TIMEOUT),
        WHISPER_DEVICE=read_str(
            "WHISPER_DEVICE", defaults.WHISPER_DEVICE, strip=True, lower=True
        ),
        WHISPER_COMPUTE_TYPE=read_str(
            "WHISPER_COMPUTE_TYPE", defaults.WHISPER_COMPUTE_TYPE, strip=True
        ),
        WHISPER_MODEL_PATH=model_path,
        WHISPER_OFFLINE=read_bool("WHISPER_OFFLINE", default=defaults.WHISPER_OFFLINE),
        ENABLE_DOCS=read_bool("ENABLE_DOCS", default=defaults.ENABLE_DOCS),
        LOG_LEVEL=read_str("LOG_LEVEL", defaults.LOG_LEVEL),
        TEMP_DIR=temp_dir,
        ALLOW_UNAUTHENTICATED=read_bool(
            "ALLOW_UNAUTHENTICATED", default=defaults.ALLOW_UNAUTHENTICATED
        ),
        MAX_AUDIO_SIZE=read_int("MAX_AUDIO_SIZE", defaults.MAX_AUDIO_SIZE),
        MAX_AUDIO_DURATION=read_int("MAX_AUDIO_DURATION", defaults.MAX_AUDIO_DURATION),
        MAX_CONCURRENT_TRANSCRIPTIONS=read_int(
            "MAX_CONCURRENT_TRANSCRIPTIONS",
            defaults.MAX_CONCURRENT_TRANSCRIPTIONS,
        ),
        MAX_WAITING_DOCUMENTS=read_int(
            "MAX_WAITING_DOCUMENTS", defaults.MAX_WAITING_DOCUMENTS
        ),
        MAX_WAITING_TRANSCRIPTIONS=read_int(
            "MAX_WAITING_TRANSCRIPTIONS", defaults.MAX_WAITING_TRANSCRIPTIONS
        ),
        AUDIODOC_AUDIO_KEY=read_str(
            "AUDIODOC_AUDIO_KEY", defaults.AUDIODOC_AUDIO_KEY, strip=True
        ),
        AUDIODOC_DOCUMENT_KEY=read_str(
            "AUDIODOC_DOCUMENT_KEY", defaults.AUDIODOC_DOCUMENT_KEY, strip=True
        ),
    )

    if reader.errors:
        raise ConfigError(reader.errors)

    return result


@lru_cache(maxsize=1)
def _load_cached_settings() -> Settings:
    return load_settings(os.environ)


@dataclass(slots=True)
class _SettingsState:
    """Hold mutable state behind the settings compatibility proxy."""

    override: Settings | None = None


_settings_state = _SettingsState()


def get_settings() -> Settings:
    """Return the process-wide cached settings."""
    if _settings_state.override is not None:
        return _settings_state.override
    return _load_cached_settings()


def reset_settings_cache() -> None:
    """Clear cached settings so tests can reload a changed environment."""
    _settings_state.override = None
    _load_cached_settings.cache_clear()


def _set_setting(name: str, value: object) -> None:
    """Replace one cached field for compatibility with existing test patches."""
    if name not in {item.name for item in fields(Settings)}:
        raise AttributeError(name)

    changes: dict[str, Any] = {name: value}
    updated = replace(get_settings(), **changes)
    baseline = _load_cached_settings()
    _settings_state.override = None if updated == baseline else updated


class _SettingsProxy:
    """Resolve settings lazily for module-level attribute access."""

    def __getattr__(self, name: str) -> object:
        return getattr(get_settings(), name)

    def __setattr__(self, name: str, value: object) -> None:
        _set_setting(name, value)

    def __delattr__(self, name: str) -> None:
        """Restore a setting to its cached environment value."""
        _set_setting(name, getattr(_load_cached_settings(), name))


settings: Settings = cast("Settings", _SettingsProxy())
