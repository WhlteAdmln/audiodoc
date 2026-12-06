# Copyright (c) 2026 Nikolai Zelensky
"""Fail-closed startup validation of the API keys."""

from itertools import combinations

from audiodoc.config import Settings, key_names
from audiodoc.core.keys import split_keys

MIN_KEY_LENGTH = 16


class _SharedAPIKeyError(RuntimeError):
    """Raised when API keys are shared between protected APIs."""

    def __init__(self) -> None:
        """Initialize the shared API key error."""
        super().__init__(
            "AUDIODOC_AUDIO_KEY and AUDIODOC_DOCUMENT_KEY "
            "must not share any key values."
        )


def check_security_settings(settings: Settings) -> None:
    """Fail closed when the keys of the enabled engines are absent, short or shared."""
    missing: list[str] = []
    non_ascii: list[str] = []
    configured_keys: dict[str, set[str]] = {}
    names = key_names(settings.AUDIODOC_ENGINES)

    for name in names:
        value: str = getattr(settings, name)
        configured = set(split_keys(value))
        configured_keys[name] = configured

        if not configured:
            missing.append(name)
        if not value.isascii():
            non_ascii.append(name)

    if missing and not settings.ALLOW_UNAUTHENTICATED:
        raise RuntimeError(
            "Missing API keys: " + ", ".join(missing) + ". "
            "Set them in .env (and give each client the same values) "
            "or set ALLOW_UNAUTHENTICATED=true for local development only."
        )

    if non_ascii:
        raise RuntimeError(
            "API keys must contain only ASCII characters: "
            + ", ".join(non_ascii)
            + ". Replace them with keys made of ASCII characters only."
        )

    if any(
        first & second for first, second in combinations(configured_keys.values(), 2)
    ):
        raise _SharedAPIKeyError

    short = [
        name
        for name in names
        if any(len(key) < MIN_KEY_LENGTH for key in configured_keys[name])
    ]
    if short:
        raise RuntimeError(
            f"API keys must be at least {MIN_KEY_LENGTH} characters long: "
            + ", ".join(short)
            + ". Replace them with longer random keys."
        )
