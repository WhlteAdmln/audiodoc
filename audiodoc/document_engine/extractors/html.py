# Copyright (c) 2026 Nikolai Zelensky
"""Turn HTML pages and EPUB chapters into headings, paragraphs, lists and tables."""

from collections.abc import Callable, Generator, Iterable, Iterator
from enum import Enum

from bs4 import (
    BeautifulSoup,
    Comment,
    Declaration,
    Doctype,
    ProcessingInstruction,
    Tag,
)
from bs4.element import NavigableString, PageElement

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    Block,
    Heading,
    ListBlock,
    ListItem,
    Paragraph,
    Quote,
    Table,
)
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.limits import MAX_LIST_DEPTH

HIDDEN_TAGS = frozenset({"script", "style", "noscript", "nav", "head", "title"})
HEADING_LEVELS = {f"h{level}": level for level in range(1, 7)}
LIST_TAGS = frozenset({"ul", "ol"})
ORDERED_LIST_TAG = "ol"
ITEM_TAG = "li"
ROW_TAG = "tr"
HEADER_CELL_TAG = "th"
LINE_BREAK_TAG = "br"
BLOCK_TAGS = frozenset(
    {
        *HEADING_LEVELS,
        *LIST_TAGS,
        "address",
        "article",
        "aside",
        "blockquote",
        "body",
        "caption",
        "center",
        "dd",
        "details",
        "dialog",
        "div",
        "dl",
        "dt",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "form",
        "header",
        "hgroup",
        "hr",
        "html",
        "legend",
        "li",
        "main",
        "p",
        "pre",
        "section",
        "summary",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
    }
)
NO_UNITS: frozenset[str] = frozenset()
_MARKUP_STRINGS = (Comment, Declaration, Doctype, ProcessingInstruction)


class _Break(Enum):
    """A line break inside a run of text or the boundary of a block element."""

    LINE = "line"
    BLOCK = "block"


_Event = str | _Break | Tag


def _events(root: Tag, units: frozenset[str]) -> Iterator[_Event]:
    """Yield the text, the breaks and the unit elements under a root in order.

    A unit element is yielded whole instead of its contents. The walk keeps its own
    stack, so the nesting depth is not bound by the Python recursion limit.
    """
    pending: list[PageElement | _Break] = [*reversed(root.contents)]
    while pending:
        node = pending.pop()
        match node:
            case _Break():
                yield node
            case Tag() if node.name in units:
                yield node
            case Tag() if node.name == LINE_BREAK_TAG:
                yield _Break.LINE
            case Tag() if node.name in BLOCK_TAGS:
                yield _Break.BLOCK
                pending.extend((_Break.BLOCK, *reversed(node.contents)))
            case Tag() if node.name not in HIDDEN_TAGS:
                pending.extend(reversed(node.contents))
            case NavigableString() if not isinstance(node, _MARKUP_STRINGS):
                yield str(node)


def _lines(events: Iterable[_Event]) -> list[str]:
    """Return the non-empty lines of the text events with whitespace collapsed."""
    lines: list[list[str]] = [[]]
    for event in events:
        if isinstance(event, str):
            lines[-1].append(event)
        elif isinstance(event, _Break):
            lines.append([])
    return [text for line in lines if (text := " ".join("".join(line).split()))]


def _text(tag: Tag) -> str:
    """Return the text of an element on one line."""
    return " ".join(_lines(_events(tag, NO_UNITS)))


def _item(tag: Tag, depth: int) -> ListItem:
    """Return a list item with the lists under it as nested items."""
    events = list(_events(tag, LIST_TAGS))
    nested = tuple(
        item
        for event in events
        if isinstance(event, Tag)
        for item in _items(event, depth + 1)
    )
    return ListItem(" ".join(_lines(events)), nested)


def _items(tag: Tag, depth: int) -> tuple[ListItem, ...]:
    """Return the items of a list at a depth, leaving out empty items.

    A list placed directly in the list nests under the item before it. A list
    deeper than the depth cap is one item with its whole text, which also bounds
    the recursion.
    """
    if depth > MAX_LIST_DEPTH:
        return (ListItem(_text(tag)),)
    items: list[ListItem] = []
    for child in tag.find_all((ITEM_TAG, *LIST_TAGS), recursive=False):
        if child.name != ITEM_TAG:
            nested = _items(child, depth + 1)
            if items:
                items[-1] = ListItem(items[-1].text, items[-1].items + nested)
            else:
                items.extend(nested)
        elif (item := _item(child, depth)).text or item.items:
            items.append(item)
    return tuple(items)


def _rows(table: Tag) -> Iterator[Tag]:
    """Yield the rows of a table without the rows of the tables nested in it."""
    for child in table.find_all((ROW_TAG, "thead", "tbody", "tfoot"), recursive=False):
        if child.name == ROW_TAG:
            yield child
        else:
            yield from child.find_all(ROW_TAG, recursive=False)


def _table(table: Tag) -> Iterator[Block]:
    """Yield the caption and the table, its first row of header cells first."""
    for caption in table.find_all("caption", recursive=False):
        if text := _text(caption):
            yield Paragraph(text)
    header: list[tuple[str, ...]] = []
    body: list[tuple[str, ...]] = []
    for row in _rows(table):
        cells = row.find_all(("th", "td"), recursive=False)
        texts = tuple(_text(cell) for cell in cells)
        if not any(texts):
            continue
        if not header and all(cell.name == HEADER_CELL_TAG for cell in cells):
            header.append(texts)
        else:
            body.append(texts)
    if header or body:
        yield Table((*header, *body))


def _list(tag: Tag) -> Iterator[Block]:
    """Yield the list with its nested items, if it has any."""
    if items := _items(tag, 1):
        yield ListBlock(items, ordered=tag.name == ORDERED_LIST_TAG)


def _preformatted(tag: Tag) -> Iterator[Block]:
    """Yield the preformatted text with its lines and indentation, if it has any."""
    if (text := tag.get_text().strip("\n")).strip():
        yield Paragraph(text)


def _heading(tag: Tag) -> Iterator[Block]:
    """Yield the heading of the level of its tag, if it has text."""
    if text := _text(tag):
        yield Heading(HEADING_LEVELS[tag.name], text)


def _quote(tag: Tag) -> Iterator[Block]:
    """Yield the quotation with a line per paragraph, if it has text."""
    if lines := _lines(_events(tag, NO_UNITS)):
        yield Quote("\n".join(lines))


def _paragraph(tag: Tag) -> Iterator[Block]:
    """Yield the paragraph with its line breaks, if it has text."""
    if lines := _lines(_events(tag, NO_UNITS)):
        yield Paragraph("\n".join(lines))


UNIT_READERS: dict[str, Callable[[Tag], Iterator[Block]]] = {
    **dict.fromkeys(HEADING_LEVELS, _heading),
    **dict.fromkeys(LIST_TAGS, _list),
    "p": _paragraph,
    "blockquote": _quote,
    "pre": _preformatted,
    "table": _table,
}
UNIT_TAGS = frozenset(UNIT_READERS)


def markup_blocks(root: Tag, deadline: Deadline) -> Generator[Block]:
    """Yield the blocks of the markup under a root in document order.

    Text outside the heading, paragraph, quotation, list and table elements becomes
    a paragraph that ends at the boundary of a block element, and inline elements
    stay inside their sentence. Scripts, styles, navigation and the head are left
    out, and a link keeps its text without its address.
    """
    run: list[_Event] = []
    for event in _events(root, UNIT_TAGS):
        deadline.check()
        if isinstance(event, str) or event is _Break.LINE:
            run.append(event)
            continue
        if lines := _lines(run):
            yield Paragraph("\n".join(lines))
        run.clear()
        if isinstance(event, Tag):
            yield from UNIT_READERS[event.name](event)
    if lines := _lines(run):
        yield Paragraph("\n".join(lines))


def extract_html(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield the blocks of the page, led by its title when the body has no h1."""
    context.deadline.check()
    soup = BeautifulSoup(data, "html.parser")
    root = soup.body or soup
    if root.find("h1") is None and soup.title and (title := _text(soup.title)):
        yield Heading(1, title)
    yield from markup_blocks(root, context.deadline)
