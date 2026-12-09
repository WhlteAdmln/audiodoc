# Copyright (c) 2026 Nikolai Zelensky
"""Render document blocks as the Markdown the document engine returns."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from audiodoc.document_engine.blocks import (
    Block,
    Formula,
    Heading,
    ListBlock,
    Note,
    Paragraph,
    Quote,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.messages import SECTION_LABELS
from audiodoc.document_engine.rendering import Fragment

_BLOCK_SEPARATOR = "\n\n"
_ROW_SEPARATOR = "\n"
_COMMENT = "<!-- {} -->"
_HEADING = "## {}"
_SECTION_MARKUP = {
    SectionKind.PAGE: _COMMENT,
    SectionKind.SLIDE: _COMMENT,
    SectionKind.SHEET: _HEADING,
    SectionKind.CHAPTER: _HEADING,
    SectionKind.FILE: _HEADING,
}


@dataclass(frozen=True)
class MarkdownRenderer:
    """Render blocks as CommonMark with GFM tables.

    Blocks are separated by a blank line and their text is not escaped. Pages and
    slides become HTML comments, so they do not compete with the headings of the
    document, while sheets, chapters and files become second-level headings. A
    heading, a list item and a table cell keep to one line, each line break a space.
    A nested list is numbered or bulleted by its own type and indented by the width
    of its parent marker, as CommonMark requires. A table yields its header with the
    delimiter row and then each body row as whole fragments, so a cut never splits a
    row.
    """

    labels: Mapping[str, str] = field(default_factory=lambda: SECTION_LABELS)

    def render(self, block: Block) -> Iterator[Fragment]:
        """Yield the Markdown fragments of a block, none when it shows nothing."""
        if isinstance(block, Table):
            yield from _table(block.rows)
        elif text := self._text(block):
            yield Fragment(text, _BLOCK_SEPARATOR)

    def _text(self, block: Block) -> str:
        match block:
            case Heading(level=level, text=text):
                markup = f"{'#' * level} {_line(text)}"
            case Paragraph(text=text):
                markup = text
            case Note(text=text) | Quote(text=text):
                markup = "\n".join(
                    f"> {line}" if line else ">" for line in text.split("\n")
                )
            case Formula(latex=latex):
                markup = f"$${latex}$$"
            case Section(kind=kind, label=label) if label:
                markup = _SECTION_MARKUP[kind].format(
                    self.labels[kind].format(label=label)
                )
            case ListBlock():
                markup = "\n".join(_list(block, ""))
            case _:
                markup = ""
        return markup


def _list(block: ListBlock, indent: str) -> Iterator[str]:
    """Yield the line of each item, followed by the lists nested under it."""
    for number, item in enumerate(block.items, start=1):
        marker = f"{number}." if block.ordered else "-"
        yield f"{indent}{marker} {_line(item.text)}"
        for nested in item.lists:
            yield from _list(nested, indent + " " * (len(marker) + 1))


def _table(rows: tuple[tuple[str, ...], ...]) -> Iterator[Fragment]:
    """Yield the header with its delimiter row, then each body row."""
    if not rows:
        return
    width = max(len(row) for row in rows)
    header, *body = rows
    delimiter = _row(("---",) * width, width)
    yield Fragment(f"{_row(header, width)}\n{delimiter}", _BLOCK_SEPARATOR, whole=True)
    for row in body:
        yield Fragment(_row(row, width), _ROW_SEPARATOR, whole=True)


def _row(cells: tuple[str, ...], width: int) -> str:
    """Return a GFM table row of the cells, padded with empty cells to the width."""
    padded = (*(_cell(cell) for cell in cells), *("",) * (width - len(cells)))
    return f"| {' | '.join(padded)} |"


def _cell(text: str) -> str:
    """Escape the vertical bars of a cell and replace its line breaks by spaces."""
    return _line(text.replace("|", "\\|"))


def _line(text: str) -> str:
    """Return a text with each line break replaced by a space."""
    return " ".join(text.splitlines())
