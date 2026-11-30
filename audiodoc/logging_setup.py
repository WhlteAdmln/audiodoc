# Copyright (c) 2026 Nikolai Zelensky
"""Configure structured application logging with request IDs and secret redaction."""

import logging
from collections.abc import Iterable

from audiodoc.common.request_id import RequestIdFilter
from audiodoc.env_readers import split_keys
from audiodoc.log_filters import SecretsFilter

LOG_FORMAT = "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"


def split_secrets(*key_lists: str) -> tuple[str, ...]:
    """Split comma-separated API key lists into individual non-empty secrets."""
    return tuple(key for value in key_lists for key in split_keys(value))


def configure_logging(level: str, secrets: Iterable[str] = ()) -> None:
    """Set root logging level, a consistent format, and security filters.

    Args:
        level: Logging level name, such as ``INFO`` or ``WARNING``.
        secrets: Configured values that must be redacted from messages and tracebacks.
    """
    numeric_level = getattr(logging, str(level).upper(), logging.INFO)
    if not isinstance(numeric_level, int):
        numeric_level = logging.INFO

    logging.basicConfig(level=numeric_level, format=LOG_FORMAT)
    root = logging.getLogger()
    root.setLevel(numeric_level)

    secret_filter = SecretsFilter(tuple(secrets))
    for handler in root.handlers:
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        if not any(isinstance(item, RequestIdFilter) for item in handler.filters):
            handler.addFilter(RequestIdFilter())
        for stale in [f for f in handler.filters if isinstance(f, SecretsFilter)]:
            handler.removeFilter(stale)
        handler.addFilter(secret_filter)
