# Copyright (c) 2026 Nikolai Zelensky
"""Assemble the text of a document from its blocks within a budget and a deadline."""

from collections.abc import Iterable
from dataclasses import dataclass

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Omission
from audiodoc.document_engine.rendering import Fragment, Renderer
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
    text budget and stops pulling blocks at the first fragment that does not fit.
    A fragment is cut at the last character that fits, unless the renderer marks it
    whole, as a table row, which is then dropped. An omission renders nothing and
    only records its reason.
    """

    def __init__(
        self, renderer: Renderer, budget: TextBudget, deadline: Deadline
    ) -> None:
        """Prepare an assembly for one document."""
        self._renderer = renderer
        self._budget = budget
        self._deadline = deadline
        self._parts: list[str] = []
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
        if isinstance(block, Omission):
            self._omit(block.reason)
            return
        for fragment in self._renderer.render(block):
            self._add(fragment)
            if isinstance(self._state, Stopped):
                break

    def _add(self, fragment: Fragment) -> None:
        lead = fragment.separator if self._parts else ""
        room = self._budget.limit - self._budget.used
        if fragment.whole and len(lead) + len(fragment.text) > room:
            self._stop()
            return
        piece = self._budget.add(fragment.text, separator_length=len(lead))
        if piece:
            self._parts.append(lead + piece)
        if len(piece) < len(fragment.text):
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
