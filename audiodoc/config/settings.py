# Copyright (c) 2026 Nikolai Zelensky
"""Application settings read from the environment."""

import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from types import MappingProxyType

from audiodoc.document_engine.config import DocumentConfig
from audiodoc.env_readers import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    LOG_LEVELS,
    MAX_PORT,
    get_bool,
    get_home_dir,
    get_int,
    resolve_home_path,
    resolve_temp_dir,
)
from audiodoc.transcription_engine.config import (
    AUTO_LANGUAGE,
    ModelConfig,
    TranscriptionConfig,
    TranscriptionLimits,
    whisper_language_codes,
)

TRANSCRIPTION_ENGINE = "transcription"
DOCUMENT_ENGINE = "document"
ENGINE_KEYS: Mapping[str, str] = MappingProxyType(
    {
        TRANSCRIPTION_ENGINE: "AUDIODOC_AUDIO_KEY",
        DOCUMENT_ENGINE: "AUDIODOC_DOCUMENT_KEY",
    }
)
ENGINE_NAMES = tuple(ENGINE_KEYS)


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
    TEMP_DIR: str = field(default_factory=lambda: str(resolve_temp_dir(get_home_dir())))

    # Authentication and resource limits.
    ALLOW_UNAUTHENTICATED: bool = False
    MAX_AUDIO_SIZE: int = 25 * 1024 * 1024
    MAX_AUDIO_DURATION: int = 600
    MAX_CONCURRENT_TRANSCRIPTIONS: int = 1
    MAX_WAITING_DOCUMENTS: int = 4
    MAX_WAITING_TRANSCRIPTIONS: int = 4

    # Enabled engines and their API keys.
    AUDIODOC_ENGINES: tuple[str, ...] = ENGINE_NAMES
    AUDIODOC_AUDIO_KEY: str = ""
    AUDIODOC_DOCUMENT_KEY: str = ""

    def transcription(self) -> TranscriptionConfig:
        """Return the config of the transcription engine built from these settings."""
        return TranscriptionConfig(
            model=ModelConfig(
                size=self.WHISPER_MODEL_SIZE,
                path=self.WHISPER_MODEL_PATH,
                device=self.WHISPER_DEVICE,
                compute_type=self.WHISPER_COMPUTE_TYPE,
                cpu_threads=self.WHISPER_CPU_THREADS,
                offline=self.WHISPER_OFFLINE,
            ),
            limits=TranscriptionLimits(
                max_size=self.MAX_AUDIO_SIZE,
                max_duration=self.MAX_AUDIO_DURATION,
                timeout=self.WHISPER_TIMEOUT,
                max_concurrent=self.MAX_CONCURRENT_TRANSCRIPTIONS,
                max_waiting=self.MAX_WAITING_TRANSCRIPTIONS,
            ),
            language=self.WHISPER_LANGUAGE,
            beam_size=self.WHISPER_BEAM_SIZE,
            temp_dir=resolve_temp_dir(get_home_dir(), self.TEMP_DIR),
            key=self.AUDIODOC_AUDIO_KEY,
        )

    def document(self) -> DocumentConfig:
        """Return the config of the document engine built from these settings."""
        return DocumentConfig(
            max_waiting=self.MAX_WAITING_DOCUMENTS, key=self.AUDIODOC_DOCUMENT_KEY
        )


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

    def read_log_level(self, name: str, default: str) -> str:
        """Return the uppercase logging level, or the default after an error."""
        value = self.read_str(name, default, strip=True).upper() or default
        if value in LOG_LEVELS:
            return value
        self.errors.append(
            f"Setting {name} must be one of {', '.join(LOG_LEVELS)}."
            f" Got: {self.environ.get(name, default)!r}"
        )
        return default

    def read_host(self, name: str, default: str) -> str:
        """Return the bind address, or the default after recording an error."""
        value = self.read_str(name, default, strip=True) or default
        if not any(character.isspace() for character in value):
            return value
        self.errors.append(
            f"Setting {name} must be a hostname or IP address without spaces."
            f" Got: {self.environ.get(name, default)!r}"
        )
        return default

    def read_port(self, name: str, default: int) -> int:
        """Return the TCP port, or the default after recording an error."""
        value = self.read_int(name, default)
        if value <= MAX_PORT:
            return value
        self.errors.append(f"Setting {name} must be at most {MAX_PORT}. Got: {value}")
        return default

    def read_whisper_language(self, name: str, default: str) -> str:
        """Return a Whisper language code or the automatic detection value."""
        value = self.read_str(name, default, strip=True, lower=True)
        if value == AUTO_LANGUAGE or value in whisper_language_codes():
            return value
        self.errors.append(
            f"Setting {name} must be a Whisper language code or {AUTO_LANGUAGE!r}."
            f" Got: {self.environ.get(name, default)!r}"
        )
        return default

    def read_engines(self, name: str) -> tuple[str, ...]:
        """Return the enabled engines, or every engine after recording an error."""
        raw = self.environ.get(name)
        if raw is None:
            return ENGINE_NAMES
        engines = tuple(item.strip().lower() for item in raw.split(",") if item.strip())
        problem = None
        if not engines:
            problem = f"must list at least one of {', '.join(ENGINE_NAMES)}."
        elif not set(engines) <= set(ENGINE_NAMES):
            problem = f"must list only {', '.join(ENGINE_NAMES)}."
        elif len(set(engines)) < len(engines):
            problem = "must not list an engine twice."
        if problem is None:
            return engines
        self.errors.append(f"Setting {name} {problem} Got: {raw!r}")
        return ENGINE_NAMES


def key_names(engines: Iterable[str]) -> tuple[str, ...]:
    """Return the API key settings of the given engines in the engine order."""
    enabled = set(engines)
    return tuple(key for engine, key in ENGINE_KEYS.items() if engine in enabled)


def load_settings(environ: Mapping[str, str]) -> Settings:
    """Build settings from an environment mapping and collect validation errors."""
    reader = _EnvironmentReader(environ)
    read_str, read_bool, read_int = reader.read_str, reader.read_bool, reader.read_int
    read_whisper_language = reader.read_whisper_language
    read_log_level = reader.read_log_level
    read_engines = reader.read_engines
    home = get_home_dir(environ)
    defaults = Settings(TEMP_DIR=str(resolve_temp_dir(home)))

    model_path = read_str("WHISPER_MODEL_PATH", defaults.WHISPER_MODEL_PATH, strip=True)
    if model_path:
        model_path = str(resolve_home_path(model_path, home))

    temp_dir = str(resolve_temp_dir(home, read_str("BACKEND_TEMP_DIR", "")))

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
        LOG_LEVEL=read_log_level("LOG_LEVEL", defaults.LOG_LEVEL),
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
        AUDIODOC_ENGINES=read_engines("AUDIODOC_ENGINES"),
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


def load_engines(environ: Mapping[str, str]) -> tuple[str, ...]:
    """Read the enabled engines alone and collect validation errors."""
    reader = _EnvironmentReader(environ)
    engines = reader.read_engines("AUDIODOC_ENGINES")
    if reader.errors:
        raise ConfigError(reader.errors)
    return engines


def load_server_address(environ: Mapping[str, str]) -> tuple[str, int]:
    """Read the bind host and port of the server and collect validation errors."""
    reader = _EnvironmentReader(environ)
    address = (
        reader.read_host("AUDIODOC_HOST", DEFAULT_HOST),
        reader.read_port("AUDIODOC_PORT", DEFAULT_PORT),
    )
    if reader.errors:
        raise ConfigError(reader.errors)
    return address


@lru_cache(maxsize=1)
def _load_cached_settings() -> Settings:
    return load_settings(os.environ)


def get_settings() -> Settings:
    """Return the process-wide cached settings."""
    return _load_cached_settings()


def reset_settings_cache() -> None:
    """Clear cached settings so tests can reload a changed environment."""
    _load_cached_settings.cache_clear()
