# Copyright (c) 2026 Nikolai Zelensky
"""Read the embedded DJVU text layer with bounded subprocess output."""

import codecs
import logging
from pathlib import Path

from audiodoc.common.deadline import Deadline
from audiodoc.common.subprocess_runner import (
    SubprocessOutputLimitError,
    SubprocessTimeoutError,
    run_limited,
)
from audiodoc.common.text_budget import StopReason
from audiodoc.document_engine.extractors.base import ExtractContext, make_context
from audiodoc.document_engine.limits import (
    MAX_EXTRACTED_TEXT_LENGTH,
    SUBPROCESS_TIMEOUT,
)
from audiodoc.errors.djvu import DjvuTextLayerReadError, DjvuTextLayerTimeoutError

logger = logging.getLogger(__name__)


def _decode_cut_output(output: bytes) -> str:
    """Decode output cut at a byte limit, dropping a trailing partial character."""
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    return decoder.decode(output, final=False)


def extract_text_layer(
    file_path: Path,
    executable: str,
    *,
    context: ExtractContext | None = None,
    deadline: Deadline | None = None,
) -> str:
    """Run ``djvutxt`` with a byte cap derived from the maximum text size.

    A text layer above the cap is cut there and marks the result truncated.
    """
    ctx = make_context(context, deadline=deadline)
    ctx.check()
    remaining = ctx.deadline.remaining()
    if remaining <= 0:
        ctx.check()
    try:
        return_code, output, stderr = run_limited(
            [executable, str(file_path)],
            timeout=min(SUBPROCESS_TIMEOUT, max(remaining, 0.001)),
            max_output=MAX_EXTRACTED_TEXT_LENGTH * 4,
        )
    except SubprocessOutputLimitError as error:
        ctx.check()
        ctx.budget.mark_truncated(StopReason.TEXT_LIMIT)
        return _decode_cut_output(error.output).strip()
    except SubprocessTimeoutError as error:
        ctx.check()
        raise DjvuTextLayerTimeoutError from error

    if return_code != 0:
        logger.warning(
            "djvutxt failed: stderr=%r", stderr.decode("utf-8", errors="replace")
        )
        raise DjvuTextLayerReadError
    ctx.check()
    return output.decode("utf-8", errors="replace").strip()
