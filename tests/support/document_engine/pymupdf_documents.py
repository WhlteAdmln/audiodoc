# Copyright (c) 2026 Nikolai Zelensky
"""Fake PyMuPDF documents, pages and pixmaps for PDF extraction tests."""

from collections.abc import Iterator, Sequence
from types import SimpleNamespace
from typing import Self


class FakePixmap:
    """Return fixed bytes for a rendered page."""

    @staticmethod
    def tobytes(image_format: str) -> bytes:
        """Return placeholder PNG bytes and accept only the PNG format."""
        expected_image_format = "png"
        assert image_format == expected_image_format
        return b"fake-png"


class FakePage:
    """Return a text layer and remember the arguments used to render the page."""

    def __init__(self, text: str = "", *, drawn: bool = True) -> None:
        """Store the text layer of an A4 page and whether the page draws anything."""
        self.text = text
        self.drawn = drawn
        self.render_arguments: dict[str, object] | None = None
        self.rect = SimpleNamespace(width=595.276, height=841.89)

    def get_text(self, kind: str) -> str:
        """Return the text layer and accept only plain text extraction."""
        expected_kind = "text"
        assert kind == expected_kind
        return self.text

    def get_bboxlog(self) -> list[tuple[str, tuple[float, ...]]]:
        """Return one drawn image for a drawn page and nothing for a blank page."""
        if self.drawn:
            return [("fill-image", (0.0, 0.0, 595.276, 841.89))]
        return []

    def get_pixmap(self, **kwargs: object) -> FakePixmap:
        """Record the render arguments and return a fake pixmap."""
        self.render_arguments = kwargs
        return FakePixmap()


class HugePdfPage:
    """Describe a page too large to render, with an empty text layer."""

    rect = SimpleNamespace(width=72_000.0, height=72_000.0)

    @staticmethod
    def get_bboxlog() -> list[tuple[str, tuple[float, ...]]]:
        """Return one image that covers the whole page."""
        return [("fill-image", (0.0, 0.0, 72_000.0, 72_000.0))]

    @staticmethod
    def get_pixmap(**_kwargs: object) -> None:
        """Fail because a page this large must never be rendered."""
        raise AssertionError

    @staticmethod
    def get_text(kind: str) -> str:
        """Return an empty text layer and accept only plain text extraction."""
        expected_kind = "text"
        assert kind == expected_kind
        return ""


class FakeDocument:
    """Iterate over the given pages and report a page count."""

    def __init__(self, pages: Sequence[object], page_count: int | None = None) -> None:
        """Store the pages and the page count, which defaults to their number."""
        self.pages = pages
        self.page_count = len(pages) if page_count is None else page_count
        self.closed = False

    def __enter__(self) -> Self:
        """Return the document itself."""
        return self

    def __exit__(self, *_args: object) -> bool:
        """Record that the document was closed and leave exceptions to the caller."""
        self.closed = True
        return False

    def __iter__(self) -> Iterator[object]:
        """Iterate over the pages."""
        return iter(self.pages)
