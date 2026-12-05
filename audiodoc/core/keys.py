# Copyright (c) 2026 Nikolai Zelensky
"""Parsing of comma-separated API key lists."""


def split_keys(value: str) -> tuple[str, ...]:
    """Split a comma-separated list of API keys into stripped non-empty keys."""
    return tuple(key.strip() for key in value.split(",") if key.strip())
