# Copyright (c) 2026 Nikolai Zelensky
"""Count extracted text incrementally so large documents stop early.

The budget accounts for the separator inserted between accepted chunks and
never allows the final joined text to exceed its configured character limit.
It records the first reason that stopped the extraction.
"""

from enum import StrEnum


class StopReason(StrEnum):
    """Why an extraction stopped before the end of its source."""

    NONE = "none"
    TEXT_LIMIT = "text_limit"
    PAGE_LIMIT = "page_limit"
    ROW_LIMIT = "row_limit"
    COLUMN_LIMIT = "column_limit"


class _InvalidTextBudgetLimitError(ValueError):
    """Raised when the text budget limit is invalid."""

    def __init__(self) -> None:
        """Initialize the validation error."""
        super().__init__("limit must be a positive integer")


class _InvalidTextChunkTypeError(TypeError):
    """Raised when a text budget receives a non-string chunk."""

    def __init__(self) -> None:
        """Initialize the validation error."""
        super().__init__("text must be a string")


class _InvalidSeparatorLengthError(ValueError):
    """Raised when the text separator length is invalid."""

    def __init__(self) -> None:
        """Initialize the validation error."""
        super().__init__("separator_length must be a non-negative integer")


class _InvalidStopReasonError(ValueError):
    """Raised when a budget is marked truncated without a stop reason."""

    def __init__(self) -> None:
        """Initialize the validation error."""
        super().__init__("reason must name the limit that stopped extraction")


class TextBudget:
    """A monotonic character budget for one document extraction operation."""

    def __init__(self, limit: int) -> None:
        """Create a budget with a positive maximum number of output characters."""
        if isinstance(limit, bool) or not _is_integer(limit) or limit < 1:
            raise _InvalidTextBudgetLimitError
        self.limit = limit
        self.used = 0
        self._has_content = False
        self._stop_reason = StopReason.NONE

    @property
    def exhausted(self) -> bool:
        """Whether no additional character can be accepted."""
        return self.used >= self.limit

    @property
    def truncated(self) -> bool:
        """Whether extracted content was omitted because of an output limit."""
        return self._stop_reason is not StopReason.NONE

    @property
    def stop_reason(self) -> StopReason:
        """The first limit that stopped the extraction, or ``NONE``."""
        return self._stop_reason

    def mark_truncated(self, reason: StopReason) -> None:
        """Mark output incomplete when extraction stops while source input remains.

        Args:
            reason: The limit that stopped the extraction. Only the first
                recorded reason is kept.

        """
        if reason is StopReason.NONE:
            raise _InvalidStopReasonError
        self._stop(reason)

    def add(self, text: str, *, separator_length: int = 1) -> str:
        """Accept a chunk, returning its possibly truncated text.

        Args:
            text: Next text chunk to append to the accumulated result.
            separator_length: Number of characters used to separate this chunk
                from the previous non-empty chunk (default: one newline).

        Returns:
            The accepted part of ``text``. Join accepted chunks with a
            separator of the same length to produce a string within the limit.

        """
        if not isinstance(text, str):
            raise _InvalidTextChunkTypeError
        if (
            isinstance(separator_length, bool)
            or not _is_integer(separator_length)
            or separator_length < 0
        ):
            raise _InvalidSeparatorLengthError
        if not text:
            return ""
        if self.exhausted:
            self._stop(StopReason.TEXT_LIMIT)
            return ""

        separator = separator_length if self._has_content else 0
        remaining = self.limit - self.used - separator
        if remaining <= 0:
            self._stop(StopReason.TEXT_LIMIT)
            self.used = self.limit
            return ""

        piece = text[:remaining]
        self.used += separator + len(piece)
        self._has_content = self._has_content or bool(piece)
        if len(piece) < len(text):
            self._stop(StopReason.TEXT_LIMIT)
        return piece

    def is_truncated(self) -> bool:
        """Return the current truncation state."""
        return self.truncated

    def _stop(self, reason: StopReason) -> None:
        if self._stop_reason is StopReason.NONE:
            self._stop_reason = reason


def _is_integer(value: object) -> bool:
    return isinstance(value, int)
