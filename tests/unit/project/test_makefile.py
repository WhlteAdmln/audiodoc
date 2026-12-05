# Copyright (c) 2026 Nikolai Zelensky
"""Regression tests for the recipes of the Makefile."""

from __future__ import annotations

import re
from pathlib import Path


def _recipe(target: str) -> list[str]:
    makefile = Path(__file__).resolve().parents[3].joinpath("Makefile")
    match = re.search(
        rf"^{re.escape(target)}:.*\n((?:\t.*\n)*)",
        makefile.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    return [] if match is None else match.group(1).splitlines()


def test_downloads_the_pinned_tiny_model_before_the_e2e_test() -> None:
    command = (
        '\t$(PYTHON) -c "from faster_whisper.utils import download_model; '
        "from audiodoc.transcription_engine.model_revisions import MODEL_REVISIONS; "
        "download_model('tiny', revision=MODEL_REVISIONS['tiny'])\""
    )
    assert command in _recipe("test-e2e"), (
        "the test-e2e recipe does not download the pinned tiny model"
    )
