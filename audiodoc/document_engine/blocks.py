# Copyright (c) 2026 Nikolai Zelensky
"""Document blocks that extractors produce and renderers turn into text.

A block describes the structure of a document part without its output format, so
one renderer formats every document and the assembler can apply the text budget
between blocks.
"""

from dataclasses import dataclass
from enum import StrEnum

from audiodoc.document_engine.text_budget import StopReason

MAX_HEADING_LEVEL = 6
SLIDE_TITLE_LEVEL = 2


class SectionKind(StrEnum):
    """The kind of document part a section starts."""

    PAGE = "page"
    SLIDE = "slide"
    SHEET = "sheet"
    CHAPTER = "chapter"
    FILE = "file"


@dataclass(frozen=True)
class Heading:
    """A heading of a level from one to six."""

    level: int
    text: str


@dataclass(frozen=True)
class Paragraph:
    """A run of text."""

    text: str


@dataclass(frozen=True)
class ListItem:
    """An item of a list with the lists nested under it, each of its own type."""

    text: str
    lists: tuple["ListBlock", ...] = ()


@dataclass(frozen=True)
class ListBlock:
    """An ordered or unordered list."""

    items: tuple[ListItem, ...]
    ordered: bool


@dataclass(frozen=True)
class Table:
    """Rows of cell texts."""

    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Section:
    """The start of a page, slide, sheet, chapter or file with its label."""

    kind: SectionKind
    label: str


@dataclass(frozen=True)
class Note:
    """A note that belongs to the surrounding part, such as speaker notes."""

    text: str


@dataclass(frozen=True)
class Quote:
    """A quotation, such as a blockquote, a citation or an epigraph."""

    text: str


@dataclass(frozen=True)
class Formula:
    """A formula in LaTeX."""

    latex: str


@dataclass(frozen=True)
class Omission:
    """A part left out because of a text, row or column cap; it renders nothing."""

    reason: StopReason


Block = (
    Heading
    | Paragraph
    | ListBlock
    | Table
    | Section
    | Note
    | Quote
    | Formula
    | Omission
)
