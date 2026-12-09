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
from bs4.element import PageElement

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


def _expansion(tag: Tag) -> list[PageElement | _Break]:
    """Return what replaces an element on the walk stack, last node first.

    A line break becomes a break, a hidden element nothing, and a block element
    its contents between two block boundaries.
    """
    if tag.name == LINE_BREAK_TAG:
        return [_Break.LINE]
    contents = [] if tag.name in HIDDEN_TAGS else [*reversed(tag.contents)]
    edge = [_Break.BLOCK] if tag.name in BLOCK_TAGS else []
    return [*edge, *contents, *edge]


def _event(node: PageElement | _Break) -> _Event | None:
    """Return the event of a break, a unit element or a text node, if any."""
    if isinstance(node, (_Break, Tag)):
        return node
    return None if isinstance(node, _MARKUP_STRINGS) else str(node)


def _events(root: Tag, units: frozenset[str]) -> Iterator[_Event]:
    """Yield the text, the breaks and the unit elements under a root in order.

    A unit element is yielded whole instead of its contents. The walk keeps its own
    stack, so the nesting depth is not bound by the Python recursion limit.
    """
    pending: list[PageElement | _Break] = [*reversed(root.contents)]
    while pending:
        node = pending.pop()
        if isinstance(node, Tag) and node.name not in units:
            pending.extend(_expansion(node))
        elif (event := _event(node)) is not None:
            yield event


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


def _lists(tags: Iterable[Tag], depth: int) -> tuple[ListBlock, ...]:
    """Return the lists of the tags at a depth, each of its own type, with items."""
    return tuple(
        block
        for tag in tags
        if (
            block := ListBlock(_items(tag, depth), ordered=tag.name == ORDERED_LIST_TAG)
        ).items
    )


def _item(tag: Tag, depth: int) -> ListItem:
    """Return a list item with the lists under it."""
    events = list(_events(tag, LIST_TAGS))
    lists = _lists((event for event in events if isinstance(event, Tag)), depth + 1)
    return ListItem(" ".join(_lines(events)), lists)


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
            if items:
                lists = items[-1].lists + _lists((child,), depth + 1)
                items[-1] = ListItem(items[-1].text, lists)
            else:
                items.extend(_items(child, depth + 1))
        elif (item := _item(child, depth)).text or item.lists:
            items.append(item)
    return tuple(items)


def _rows(table: Tag) -> Iterator[Tag]:
    """Yield the rows of a table without the rows of the tables nested in it."""
    for child in table.find_all((ROW_TAG, "thead", "tbody", "tfoot"), recursive=False):
        if child.name == ROW_TAG:
            yield child
        else:
            yield from child.find_all(ROW_TAG, recursive=False)


def _cells(row: Tag) -> list[Tag]:
    """Return the header and data cells of a row."""
    return row.find_all(("th", "td"), recursive=False)


def _table_rows(table: Tag) -> tuple[tuple[str, ...], ...]:
    """Return the cell texts of the rows with text, header cells first.

    The first row whose cells are all header cells moves to the top.
    """
    rows = [
        (cells, tuple(_text(cell) for cell in cells))
        for cells in (_cells(row) for row in _rows(table))
    ]
    filled = [(cells, texts) for cells, texts in rows if any(texts)]
    header = next(
        (row for row in filled if all(cell.name == HEADER_CELL_TAG for cell in row[0])),
        None,
    )
    return tuple(
        texts for _, texts in sorted(filled, key=lambda row: row is not header)
    )


def _table(table: Tag) -> Iterator[Block]:
    """Yield the caption and the table, its first row of header cells first."""
    for caption in table.find_all("caption", recursive=False):
        if text := _text(caption):
            yield Paragraph(text)
    if rows := _table_rows(table):
        yield Table(rows)


def _list(tag: Tag) -> Iterator[Block]:
    """Yield the list with its nested lists, if it has items."""
    yield from _lists((tag,), 1)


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
