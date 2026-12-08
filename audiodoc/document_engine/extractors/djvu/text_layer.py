# Copyright (c) 2026 Nikolai Zelensky
"""Read the page count and the embedded DJVU text layer with one bounded call."""

import codecs
import logging
from dataclasses import dataclass
from pathlib import Path

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.errors.djvu import (
    DjvuNoPagesError,
    DjvuTextLayerReadError,
    DjvuTextLayerTimeoutError,
    DjvuTooManyPagesError,
    InvalidDjvuPageCountError,
)
from audiodoc.document_engine.limits import (
    MAX_DOCUMENT_PAGES,
    MAX_EXTRACTED_TEXT_LENGTH,
    SUBPROCESS_TIMEOUT,
)
from audiodoc.document_engine.subprocess_runner import (
    SubprocessOutputLimitError,
    SubprocessTimeoutError,
    run_limited,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TextLayer:
    """The text layer of each page read and whether the byte cap cut it."""

    pages: tuple[str, ...]
    cut: bool


def _decode_cut_output(output: bytes) -> str:
    """Decode output cut at a byte limit, dropping a trailing partial character."""
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    return decoder.decode(output, final=False)


def _page_count(line: str) -> int:
    """Validate the page count that ``djvused`` printed on its first line."""
    try:
        count = int(line.strip())
    except ValueError as error:
        raise InvalidDjvuPageCountError from error
    if count <= 0:
        raise DjvuNoPagesError
    if count > MAX_DOCUMENT_PAGES:
        raise DjvuTooManyPagesError
    return count


def _run_djvused(
    file_path: Path, executable: str, deadline: Deadline
) -> tuple[str, bool]:
    """Run ``djvused`` once and return its output and whether the byte cap cut it."""
    deadline.check()
    try:
        return_code, output, stderr = run_limited(
            [executable, str(file_path), "-e", "n; print-pure-txt"],
            timeout=min(SUBPROCESS_TIMEOUT, max(deadline.remaining(), 0.001)),
            max_output=MAX_EXTRACTED_TEXT_LENGTH * 4,
        )
    except SubprocessOutputLimitError as error:
        deadline.check()
        return _decode_cut_output(error.output), True
    except SubprocessTimeoutError as error:
        deadline.check()
        raise DjvuTextLayerTimeoutError from error
    if return_code != 0:
        logger.warning(
            "djvused failed: stderr=%r", stderr.decode("utf-8", errors="replace")
        )
        raise DjvuTextLayerReadError
    deadline.check()
    return output.decode("utf-8", errors="replace"), False


def read_pages(file_path: Path, executable: str, deadline: Deadline) -> TextLayer:
    """Return the text layer of each page, empty for a page without one.

    ``djvused`` prints the page count on its first line, then the text of every
    page followed by a form feed. Output above the byte cap is cut there and keeps
    only the pages read before the cut.
    """
    output, cut = _run_djvused(file_path, executable, deadline)
    count_line, _, layer = output.partition("\n")
    count = _page_count(count_line)
    pages = layer.split("\f")
    if cut:
        return TextLayer(tuple(pages[:count]), cut=True)
    if len(pages) != count + 1 or pages[-1].strip():
        logger.warning(
            "djvused printed %s text pages for %s pages", len(pages) - 1, count
        )
        raise DjvuTextLayerReadError
    return TextLayer(tuple(pages[:-1]), cut=False)
