# Copyright (c) 2026 Nikolai Zelensky
"""Assemble the text of a document from its blocks within a budget and a deadline."""

from collections.abc import Iterable
from dataclasses import dataclass

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Omission, Table
from audiodoc.document_engine.rendering import Renderer
from audiodoc.document_engine.text_budget import StopReason, TextBudget


@dataclass(frozen=True)
class Assembly:
    """The text assembled from a document and the limit that stopped it."""

    text: str
    stop_reason: StopReason


@dataclass(frozen=True)
class Collecting:
    """The assembler accepts blocks; ``omission`` is the first cap reported so far."""

    omission: StopReason = StopReason.NONE


@dataclass(frozen=True)
class Stopped:
    """The assembler accepts no more blocks because of ``reason``."""

    reason: StopReason


class Assembler:
    """Pull the blocks of one document and join their rendered text.

    The assembler checks the deadline between blocks, counts characters with a
    text budget and stops pulling blocks at the first one that does not fit. A
    paragraph is cut at the last character that fits, a table at the last row
    that fits. An omission renders nothing and only records its reason. The
    separator before a block is the longest one of the blocks since the last
    rendered text, so a section without a label still separates its content.
    """

    def __init__(
        self, renderer: Renderer, budget: TextBudget, deadline: Deadline
    ) -> None:
        """Prepare an assembly for one document."""
        self._renderer = renderer
        self._budget = budget
        self._deadline = deadline
        self._parts: list[str] = []
        self._gap = ""
        self._state: Collecting | Stopped = Collecting()

    def assemble(self, blocks: Iterable[Block]) -> Assembly:
        """Return the text of the blocks and the limit that stopped it."""
        for block in blocks:
            self._deadline.check()
            self._take(block)
            if isinstance(self._state, Stopped):
                break
        self._deadline.check()
        return Assembly("".join(self._parts), self._reason())

    def _take(self, block: Block) -> None:
        match block:
            case Omission(reason=reason):
                self._omit(reason)
            case Table(rows=rows):
                for row in rows:
                    self._add(self._renderer.render(Table((row,))), block, whole=True)
                    if isinstance(self._state, Stopped):
                        break
            case _:
                self._add(self._renderer.render(block), block, whole=False)

    def _add(self, text: str, block: Block, *, whole: bool) -> None:
        self._gap = max(self._gap, self._renderer.separator(block), key=len)
        if not text:
            return
        lead = self._gap if self._parts else ""
        if whole and len(lead) + len(text) > self._budget.limit - self._budget.used:
            self._stop()
            return
        piece = self._budget.add(text, separator_length=len(lead))
        if piece:
            self._parts.append(lead + piece)
            self._gap = ""
        if len(piece) < len(text):
            self._stop()

    def _omit(self, reason: StopReason) -> None:
        if self._state == Collecting():
            self._state = Collecting(reason)

    def _stop(self) -> None:
        reason = self._reason()
        self._state = Stopped(
            StopReason.TEXT_LIMIT if reason is StopReason.NONE else reason
        )

    def _reason(self) -> StopReason:
        if isinstance(self._state, Stopped):
            return self._state.reason
        return self._state.omission
