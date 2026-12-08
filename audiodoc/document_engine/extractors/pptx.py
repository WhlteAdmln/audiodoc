# Copyright (c) 2026 Nikolai Zelensky
"""Extract the slide text and tables of a PowerPoint presentation as blocks."""

from collections.abc import Generator, Iterable, Iterator
from io import BytesIO
from typing import TYPE_CHECKING, cast

from pptx import Presentation
from pptx.shapes.base import BaseShape
from pptx.shapes.group import GroupShape

if TYPE_CHECKING:
    from pptx.shapes.autoshape import Shape
    from pptx.shapes.graphfrm import GraphicFrame

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Paragraph,
    Section,
    SectionKind,
    Table,
)
from audiodoc.document_engine.extractors.base import DocumentContext


def extract_pptx(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield a section for each slide, followed by the text and tables of its shapes."""
    presentation = Presentation(BytesIO(data))
    for number, slide in enumerate(presentation.slides, start=1):
        context.deadline.check()
        yield Section(SectionKind.SLIDE, str(number))
        for shape in _iter_shapes(slide.shapes):
            context.deadline.check()
            yield from _shape_blocks(shape, context.deadline)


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
    """Yield the stripped text of a shape's text frame and its table."""
    if shape.has_text_frame:
        text_shape: Shape = cast("Shape", shape)
        if text := text_shape.text.strip():
            yield Paragraph(text)
    if shape.has_table:
        table_shape: GraphicFrame = cast("GraphicFrame", shape)
        yield _table(table_shape, deadline)


def _table(table_shape: "GraphicFrame", deadline: Deadline) -> Table:
    """Return the rows of a table that have at least one cell with text."""
    rows: list[tuple[str, ...]] = []
    for row in table_shape.table.rows:
        deadline.check()
        cells = tuple(cell.text.strip() for cell in row.cells)
        if any(cells):
            rows.append(cells)
    return Table(tuple(rows))
