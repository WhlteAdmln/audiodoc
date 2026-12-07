# Copyright (c) 2026 Nikolai Zelensky
"""Render document blocks as the plain text the document engine returns."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from audiodoc.document_engine.blocks import (
    Block,
    Formula,
    Heading,
    ListBlock,
    ListItem,
    Note,
    Paragraph,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.messages import SECTION_LABELS


@dataclass(frozen=True)
class TextRenderer:
    """Render blocks as plain text without markup.

    A section becomes its label line, a table becomes lines of cells joined by a
    vertical bar, a list becomes one line per item, nested items after their
    parent, and an omission shows nothing. Pages, chapters and files are
    separated by a blank line, every other block by a line break.
    """

    labels: Mapping[str, str] = field(default_factory=lambda: SECTION_LABELS)
    breaks: frozenset[SectionKind] = frozenset(
        (SectionKind.PAGE, SectionKind.CHAPTER, SectionKind.FILE)
    )

    def render(self, block: Block) -> str:
        """Return the plain text of a block, empty when it shows nothing."""
        lines: tuple[str, ...]
        match block:
            case (
                Heading(text=text)
                | Paragraph(text=text)
                | Note(text=text)
                | Formula(latex=text)
            ):
                lines = (text,)
            case Section(kind=kind, label=label):
                lines = (self.labels[kind].format(label=label),)
            case Table(rows=rows):
                lines = tuple(" | ".join(row) for row in rows)
            case ListBlock(items=items):
                lines = tuple(_item_lines(items))
            case _:
                lines = ()
        return "\n".join(lines)

    def separator(self, block: Block) -> str:
        """Return a blank line before a page, chapter or file, else a line break."""
        if isinstance(block, Section) and block.kind in self.breaks:
            return "\n\n"
        return "\n"


def _item_lines(items: tuple[ListItem, ...]) -> Iterator[str]:
    """Yield the text of each item, followed by the items nested under it."""
    for item in items:
        yield item.text
        yield from _item_lines(item.items)
