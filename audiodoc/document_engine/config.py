# Copyright (c) 2026 Nikolai Zelensky
"""Typed configuration of the document engine."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DocumentConfig:
    """Queue bound and access key that the document engine takes from the settings."""

    max_waiting: int
    key: str
