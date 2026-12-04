# Copyright (c) 2026 Nikolai Zelensky
"""Bearer authentication dependencies and fail-closed startup validation."""

import hmac
from collections.abc import Awaitable, Callable

from fastapi import Header, HTTPException, Request

from audiodoc.config import Settings, get_settings
from audiodoc.env_readers import split_keys

BEARER_SCHEME = "bearer"
MIN_KEY_LENGTH = 16


class _SharedAPIKeyError(RuntimeError):
    """Raised when API keys are shared between protected APIs."""

    def __init__(self) -> None:
        """Initialize the shared API key error."""
        super().__init__(
            "AUDIODOC_AUDIO_KEY and AUDIODOC_DOCUMENT_KEY "
            "must not share any key values."
        )


def require_key(
    get_expected: Callable[[Settings], str],
) -> Callable[..., Awaitable[None]]:
    """Return a FastAPI dependency validating Authorization: Bearer <key>."""

    async def dependency(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> None:
        """Validate the request header against the current expected key value."""
        configured_settings: Settings | None = getattr(
            request.app.state, "settings", None
        )
        if configured_settings is None:
            # Preserve compatibility for routers mounted without create_app().
            configured_settings = get_settings()
        expected = get_expected(configured_settings)
        if not expected:
            # Startup validation permits this only for explicit local development.
            return

        scheme, _, token = (authorization or "").partition(" ")
        accepted_keys = split_keys(expected)
        supplied = token.strip()
        valid = scheme.lower() == BEARER_SCHEME and any(
            hmac.compare_digest(supplied.encode("utf-8"), key.encode("utf-8"))
            for key in accepted_keys
        )

        if not valid:
            raise HTTPException(
                status_code=401,
                detail="Unauthorized",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return dependency


def check_security_settings(settings: Settings) -> None:
    """Fail closed when API keys are absent, short or shared between APIs."""
    missing: list[str] = []
    non_ascii: list[str] = []
    configured_keys: dict[str, set[str]] = {}
    key_names = ("AUDIODOC_AUDIO_KEY", "AUDIODOC_DOCUMENT_KEY")

    for name in key_names:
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

    if configured_keys["AUDIODOC_AUDIO_KEY"] & configured_keys["AUDIODOC_DOCUMENT_KEY"]:
        raise _SharedAPIKeyError

    short = [
        name
        for name in key_names
        if any(len(key) < MIN_KEY_LENGTH for key in configured_keys[name])
    ]
    if short:
        raise RuntimeError(
            f"API keys must be at least {MIN_KEY_LENGTH} characters long: "
            + ", ".join(short)
            + ". Replace them with longer random keys."
        )
