# Copyright (c) 2026 Nikolai Zelensky
"""Extract readable chapter text from EPUB packages."""

import io
import re
from collections.abc import Generator
from pathlib import Path
from xml.parsers import expat

from bs4 import BeautifulSoup
from ebooklib import ITEM_DOCUMENT, epub

from audiodoc.document_engine.blocks import Block, Section, SectionKind
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.html import markup_blocks

NAV_ITEM_NAME = "nav"


class _RootReachedError(Exception):
    """Stop reading the prolog of an XHTML document at its root element."""


class _InternalSubsetScan:
    """Find the DOCTYPE internal subset of an XHTML document and its entity names.

    Expat reads only the prolog, up to the root element, and loads or expands no
    entity.
    """

    def __init__(self) -> None:
        self.entities: list[bytes] = []
        self._start: int | None = None
        self._bounds: tuple[int, int] | None = None
        self._parser = expat.ParserCreate()
        self._parser.StartDoctypeDeclHandler = self._start_doctype
        self._parser.EndDoctypeDeclHandler = self._end_doctype
        self._parser.EntityDeclHandler = self._declare_entity
        self._parser.StartElementHandler = self._reach_root

    def read(self, content: bytes) -> tuple[int, int] | None:
        """Return the byte bounds of the internal subset, or None without one.

        A prolog that expat cannot read has no subset.
        """
        try:
            self._parser.ParseFile(io.BytesIO(content))
        except _RootReachedError:
            return self._bounds
        except expat.ExpatError:
            pass
        return None

    def _start_doctype(
        self, _name: str, _system_id: str | None, _public_id: str | None, internal: int
    ) -> None:
        if internal:
            self._start = self._parser.CurrentByteIndex

    def _end_doctype(self) -> None:
        if self._start is not None:
            self._bounds = (self._start, self._parser.CurrentByteIndex)

    def _declare_entity(self, name: str, is_parameter: int, *_: str | None) -> None:
        if not is_parameter:
            self.entities.append(re.escape(name.encode()))

    @staticmethod
    def _reach_root(*_: object) -> None:
        raise _RootReachedError


def _without_internal_subset(content: bytes) -> bytes:
    """Remove a DOCTYPE internal subset and references to the entities it declares.

    HTML parsers end a declaration at the first ``>``, so the rest of an internal
    subset and the unresolved references to its entities would become text.
    """
    scan = _InternalSubsetScan()
    bounds = scan.read(content)
    if bounds is None:
        return content
    start, end = bounds
    rest = content[end:]
    if scan.entities:
        rest = re.sub(b"&(?:" + b"|".join(scan.entities) + b");", b"", rest)
    return content[:start] + rest


def _chapter_markup(item: epub.EpubItem) -> str | bytes:
    """Return the chapter markup as ebooklib renders it, without an internal subset."""
    if isinstance(item.content, bytes):
        item.set_content(_without_internal_subset(item.content))
    return item.get_content()


def _reading_order(book: epub.EpubBook) -> list[epub.EpubItem]:
    """Return the documents in spine order, then those the spine leaves out."""
    position: dict[str | None, int] = {}
    for index, (idref, _) in enumerate(book.spine):
        position.setdefault(idref, index)
    return sorted(
        book.get_items_of_type(ITEM_DOCUMENT),
        key=lambda item: position.get(item.get_id(), len(position)),
    )


def extract_epub(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield an unlabeled chapter section and the blocks of each chapter with text.

    Navigation and service items are skipped, and the title of a chapter document
    is not part of its text.
    """
    book = epub.read_epub(io.BytesIO(data))
    for item in _reading_order(book):
        context.deadline.check()
        name = item.get_name().lower()
        if isinstance(item, epub.EpubNav) or NAV_ITEM_NAME in Path(name).stem.lower():
            continue

        soup = BeautifulSoup(_chapter_markup(item), "html.parser")
        blocks = markup_blocks(soup.body or soup, context.deadline)
        if (first := next(blocks, None)) is not None:
            yield Section(SectionKind.CHAPTER, "")
            yield first
            yield from blocks
