# Copyright (c) 2026 Nikolai Zelensky
"""Render one bounded DJVU page image and recognize it with OCR."""

import logging
from pathlib import Path

from audiodoc.document_engine.errors.djvu import (
    DjvuOutputTooLargeError,
    DjvuPageRenderError,
    DjvuPageTooLargeError,
    DjvuProcessingTimeoutError,
)
from audiodoc.document_engine.extractors.base import ExtractContext, make_context
from audiodoc.document_engine.limits import (
    DJVU_RENDER_MAX_SIZE,
    MAX_DJVU_PAGE_BYTES,
    SUBPROCESS_TIMEOUT,
)
from audiodoc.document_engine.ocr import extract_image_text
from audiodoc.document_engine.subprocess_runner import (
    SubprocessOutputLimitError,
    SubprocessTimeoutError,
    run_limited,
)

logger = logging.getLogger(__name__)


def _run_djvu_command(
    args: list[str],
    context: ExtractContext,
    *,
    max_output: int = 4096,
) -> tuple[int, bytes, bytes]:
    """Run one DjVuLibre command under both the process and document deadlines."""
    context.check()
    remaining = context.deadline.remaining()
    if remaining <= 0:
        context.check()
    try:
        return run_limited(
            args,
            timeout=min(SUBPROCESS_TIMEOUT, max(remaining, 0.001)),
            max_output=max_output,
        )
    except SubprocessOutputLimitError as error:
        raise DjvuOutputTooLargeError from error
    except SubprocessTimeoutError as error:
        context.check()
        raise DjvuProcessingTimeoutError from error


def _render_page_image(
    file_path: Path,
    image_path: Path,
    ddjvu: str,
    page_number: int,
    context: ExtractContext,
) -> bytes:
    """Render one DJVU page to a bounded TIFF image and return its bytes."""
    return_code, _stdout, stderr = _run_djvu_command(
        [
            ddjvu,
            "-format=tiff",
            f"-page={page_number}",
            f"-size={DJVU_RENDER_MAX_SIZE}x{DJVU_RENDER_MAX_SIZE}",
            str(file_path),
            str(image_path),
        ],
        context,
        max_output=4096,
    )
    if return_code != 0:
        logger.warning(
            "ddjvu render failed for page %s: stderr=%r",
            page_number,
            stderr.decode("utf-8", errors="replace"),
        )
        raise DjvuPageRenderError
    if not image_path.is_file():
        raise DjvuPageRenderError
    if image_path.stat().st_size > MAX_DJVU_PAGE_BYTES:
        raise DjvuPageTooLargeError
    return image_path.read_bytes()


def _recognize_rendered_page(
    file_path: Path,
    image_path: Path,
    ddjvu: str,
    page_number: int,
    context: ExtractContext,
) -> str:
    """Render one DJVU page to an image and recognize its text."""
    image_data = _render_page_image(file_path, image_path, ddjvu, page_number, context)
    context.check()
    return extract_image_text(image_data, deadline=context.deadline).strip()


def recognize_page(
    file_path: Path,
    temp_path: Path,
    ddjvu: str,
    page_number: int,
    context: ExtractContext | None = None,
) -> str:
    """Render and recognize one DJVU page, always removing the temporary image."""
    ctx = make_context(context)
    image_path = temp_path / f"page_{page_number}.tiff"
    try:
        return _recognize_rendered_page(file_path, image_path, ddjvu, page_number, ctx)
    finally:
        image_path.unlink(missing_ok=True)
