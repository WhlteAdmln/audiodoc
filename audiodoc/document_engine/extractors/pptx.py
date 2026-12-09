# Copyright (c) 2026 Nikolai Zelensky
"""Extract the slide text and tables of a PowerPoint presentation as blocks."""

from collections.abc import Generator, Iterable, Iterator
from io import BytesIO
from typing import TYPE_CHECKING, cast

from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.shapes.autoshape import Shape
from pptx.shapes.base import BaseShape
from pptx.shapes.group import GroupShape
from pptx.slide import Slide

if TYPE_CHECKING:
    from pptx.shapes.graphfrm import GraphicFrame

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    SLIDE_TITLE_LEVEL,
    Block,
    Heading,
    Note,
    Paragraph,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.lists import LeveledItem, nested_lists

TITLES = frozenset(
    {
        PP_PLACEHOLDER.TITLE,
        PP_PLACEHOLDER.CENTER_TITLE,
        PP_PLACEHOLDER.VERTICAL_TITLE,
    }
)
BODIES = frozenset(
    {
        PP_PLACEHOLDER.BODY,
        PP_PLACEHOLDER.OBJECT,
        PP_PLACEHOLDER.VERTICAL_BODY,
        PP_PLACEHOLDER.VERTICAL_OBJECT,
    }
)
VERTICAL_TAB = "\v"


def extract_pptx(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield a section for each slide, the blocks of its shapes and its notes."""
    presentation = Presentation(BytesIO(data))
    for number, slide in enumerate(presentation.slides, start=1):
        context.deadline.check()
        yield Section(SectionKind.SLIDE, str(number))
        for shape in _iter_shapes(slide.shapes):
            context.deadline.check()
            yield from _shape_blocks(shape, context.deadline)
        yield from _notes(slide)


def _iter_shapes(shapes: Iterable[BaseShape]) -> Iterator[BaseShape]:
    """Yield the shapes in document order, descending into group shapes."""
    stack = [iter(shapes)]
    while stack:
        shape = next(stack[-1], None)
        if shape is None:
            stack.pop()
        elif isinstance(shape, GroupShape):
            stack.append(iter(shape.shapes))
        else:
            yield shape


def _shape_blocks(shape: BaseShape, deadline: Deadline) -> Iterator[Block]:
    """Yield the blocks of a shape's text frame and its table."""
    if shape.has_text_frame:
        yield from _text_blocks(cast("Shape", shape))
    if shape.has_table:
        table_shape: GraphicFrame = cast("GraphicFrame", shape)
        yield _table(table_shape, deadline)


def _text_blocks(shape: Shape) -> Iterator[Block]:
    """Yield a title as a heading, a body as a list nested by paragraph level.

    The text of any other shape is one paragraph, its line breaks as newlines.
    """
    kind = shape.placeholder_format.type if shape.is_placeholder else None
    if kind in TITLES:
        yield from _title(shape.text)
    elif kind in BODIES:
        yield from nested_lists(
            [
                LeveledItem(paragraph.level, ordered=False, text=text)
                for paragraph in shape.text_frame.paragraphs
                if (text := _line(paragraph.text))
            ]
        )
    elif text := shape.text.strip():
        yield Paragraph(text.replace(VERTICAL_TAB, "\n"))


def _title(text: str) -> Iterator[Heading]:
    """Yield a slide title with text as a heading on one line."""
    if line := _line(text):
        yield Heading(SLIDE_TITLE_LEVEL, line)


def _notes(slide: Slide) -> Iterator[Note]:
    """Yield the speaker notes of a slide with text, one line for each paragraph."""
    frame = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
    if frame is not None and (
        text := "\n".join(
            line for paragraph in frame.paragraphs if (line := _line(paragraph.text))
        )
    ):
        yield Note(text)


def _line(text: str) -> str:
    """Return a text with each run of whitespace, line breaks included, as a space."""
    return " ".join(text.split())


def _table(table_shape: "GraphicFrame", deadline: Deadline) -> Table:
    """Return the rows of a table that have at least one cell with text."""
    rows: list[tuple[str, ...]] = []
    for row in table_shape.table.rows:
        deadline.check()
        cells = tuple(cell.text.strip() for cell in row.cells)
        if any(cells):
            rows.append(cells)
    return Table(tuple(rows))
