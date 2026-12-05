# Copyright (c) 2026 Nikolai Zelensky
"""Extract slide and table text from PowerPoint within the shared text budget."""

from collections.abc import Iterable, Iterator
from io import BytesIO
from typing import TYPE_CHECKING, cast

from pptx import Presentation
from pptx.shapes.base import BaseShape
from pptx.shapes.group import GroupShape
from pptx.slide import Slide

if TYPE_CHECKING:
    from pptx.shapes.autoshape import Shape
    from pptx.shapes.graphfrm import GraphicFrame

from audiodoc.document_engine.extractors.base import (
    ExtractContext,
    add_chunk,
    make_context,
)
from audiodoc.document_engine.messages import EXTRACTION_MESSAGES


def extract_pptx(data: bytes, *, context: ExtractContext | None = None) -> str:
    """Extract PPTX slide text without repeatedly summing the growing result."""
    ctx = make_context(context)
    presentation = Presentation(BytesIO(data))
    result: list[str] = []

    for index, slide in enumerate(presentation.slides):
        if _extract_slide_text(slide, index + 1, ctx, result):
            break

    ctx.check()
    return "\n".join(result)


def _extract_slide_text(
    slide: Slide,
    slide_number: int,
    ctx: ExtractContext,
    result: list[str],
) -> bool:
    ctx.check()
    if add_chunk(
        result,
        ctx,
        EXTRACTION_MESSAGES["pptx_slide_label"].format(slide_number=slide_number),
    ):
        return True

    for shape in _iter_shapes(slide.shapes):
        ctx.check()
        _extract_shape_text(shape, ctx, result)
        if ctx.budget.truncated:
            return True

    return False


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


def _extract_shape_text(
    shape: BaseShape,
    ctx: ExtractContext,
    result: list[str],
) -> None:
    if shape.has_text_frame:
        _extract_text_frame(shape, ctx, result)

    if shape.has_table and not ctx.budget.truncated:
        _extract_table_rows(shape, ctx, result)


def _extract_text_frame(
    shape: BaseShape,
    ctx: ExtractContext,
    result: list[str],
) -> None:
    """Add the stripped text of a shape's text frame when it is not empty."""
    text_shape: Shape = cast("Shape", shape)
    text = text_shape.text.strip()
    if text:
        add_chunk(result, ctx, text)


def _extract_table_rows(
    shape: BaseShape,
    ctx: ExtractContext,
    result: list[str],
) -> None:
    """Add the table rows of a shape until the budget is truncated."""
    table_shape: GraphicFrame = cast("GraphicFrame", shape)
    for row in table_shape.table.rows:
        ctx.check()
        cells = [cell.text.strip() for cell in row.cells]
        if any(cells) and add_chunk(result, ctx, " | ".join(cells)):
            break
