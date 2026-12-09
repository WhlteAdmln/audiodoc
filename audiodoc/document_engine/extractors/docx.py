# Copyright (c) 2026 Nikolai Zelensky
"""Extract headings, lists, paragraphs and tables from Word documents in body order."""

from collections.abc import Generator, Iterable, Iterator, Sequence
from dataclasses import dataclass
from io import BytesIO
from itertools import groupby
from typing import TypeAlias

from docx import Document
from docx.document import Document as WordDocument
from docx.enum.style import WD_STYLE_TYPE
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml.ns import qn
from docx.oxml.simpletypes import ST_Merge
from docx.oxml.table import CT_Row, CT_Tbl, CT_Tc
from docx.oxml.text.hyperlink import CT_Hyperlink
from docx.oxml.text.paragraph import CT_P
from docx.oxml.text.run import CT_R
from docx.oxml.xmlchemy import BaseOxmlElement

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import (
    MAX_HEADING_LEVEL,
    Block,
    Formula,
    Heading,
    Paragraph,
    Table,
)
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.lists import LeveledItem, nested_lists
from audiodoc.document_engine.extractors.omml import latex
from audiodoc.document_engine.limits import MAX_TABLE_ROW_CELLS
from audiodoc.document_engine.messages import ERROR_MESSAGES

_RowStarts: TypeAlias = dict[int, tuple[str, int]]
BODY_TEXT_OUTLINE = 9
NO_LIST = "0"
UNNUMBERED_FORMATS = frozenset({"bullet", "none"})
DEFAULT_NUMBER_FORMAT = "decimal"
ABSTRACT_NUMBER = "w:abstractNumId"
HEADING_STYLES = {
    "title": 0,
    **{f"heading {level}": level - 1 for level in range(1, 10)},
}


class _TableRowTooWideError(DocumentRejectedError):
    """Raised when a DOCX table row spans more grid cells than the limit."""

    public_message = ERROR_MESSAGES["docx_table_row_too_wide"]


@dataclass(frozen=True)
class _Traits:
    """The outline level and the list numbering a style or a paragraph sets.

    A value of None is not set and comes from the style the owner is based on.
    """

    outline: int | None = None
    number: str | None = None
    level: int | None = None

    def over(self, base: "_Traits") -> "_Traits":
        """Return these traits with the unset values taken from the base."""
        return _Traits(
            base.outline if self.outline is None else self.outline,
            base.number if self.number is None else self.number,
            base.level if self.level is None else self.level,
        )


class _Outline:
    """The heading levels and list types that styles and numbering give paragraphs.

    The styles and the numbering definitions are read once, so a paragraph costs
    a few dictionary lookups.
    """

    def __init__(self, document: WordDocument) -> None:
        styles = document.styles.element
        self._styles = _style_traits(styles.style_lst)
        default = styles.default_for(WD_STYLE_TYPE.PARAGRAPH)
        self._default = "" if default is None else default.styleId
        numbering = _numbering(document)
        self._lists = _list_definitions(numbering)
        self._links = _style_links(numbering)
        self._ordered = _ordered_levels(numbering)
        self._overrides = _overridden_levels(numbering)

    def block(self, paragraph: CT_P, text: str) -> Heading | Paragraph | LeveledItem:
        """Return the heading, list entry or paragraph a paragraph with text is."""
        style = self._styles.get(paragraph.style or self._default, _Traits())
        traits = _own_traits(paragraph).over(style)
        if traits.outline is not None and traits.outline < BODY_TEXT_OUTLINE:
            return Heading(min(traits.outline + 1, MAX_HEADING_LEVEL), text)
        level = traits.level or 0
        ordered = self._list_type(traits.number or NO_LIST, level)
        if ordered is None:
            return Paragraph(text)
        return LeveledItem(level, ordered, text)

    def _list_type(self, number: str, level: int) -> bool | None:
        """Return whether a level of a list is numbered, or None if it is undefined.

        An override of the level in the list comes first. A definition linked to
        a numbering style takes the levels of the list that style numbers, one
        link deep, so a link that leads back to itself defines no level.
        """
        if (override := self._overrides.get((number, level))) is not None:
            return override
        definition = self._lists.get(number)
        if definition in self._links:
            style = self._styles.get(self._links[definition], _Traits())
            definition = self._lists.get(style.number or NO_LIST)
        return None if definition is None else self._ordered.get((definition, level))


def extract_docx(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield the headings, lists, paragraphs with text, formulas and tables in order.

    Consecutive list paragraphs form lists; a paragraph without text does not
    end a list.
    """
    document = Document(BytesIO(data))
    _validate_table_row_widths(document, context.deadline)
    outline = _Outline(document)
    entries: list[LeveledItem] = []
    for element in document.element.body.inner_content_elements:
        context.deadline.check()
        blocks: Iterable[Block | LeveledItem] = (
            (_table(element, context.deadline),)
            if isinstance(element, CT_Tbl)
            else _paragraph(element, outline)
        )
        for block in blocks:
            if isinstance(block, LeveledItem):
                entries.append(block)
                continue
            yield from nested_lists(entries)
            entries = []
            yield block
    yield from nested_lists(entries)


def _paragraph(paragraph: CT_P, outline: _Outline) -> Iterator[Block | LeveledItem]:
    """Yield the blocks of a paragraph in their order.

    A display formula (m:oMathPara) yields a formula for each of its lines and
    splits the text of its paragraph around it, while an inline formula
    (m:oMath) stays in the text between dollar signs.
    """
    for display, children in groupby(
        paragraph, key=lambda child: child.tag == qn("m:oMathPara")
    ):
        if display:
            yield from (
                Formula(formula)
                for element in children
                for formula in _formulas(element)
            )
        elif text := "".join(_inline(child) for child in children).strip():
            yield outline.block(paragraph, text)


def _inline(element: BaseOxmlElement) -> str:
    """Return the text of a run or a link, or a formula as text in dollar signs.

    An inline formula takes single dollar signs and each line of a display
    formula double ones, separated by spaces.
    """
    if isinstance(element, CT_R | CT_Hyperlink):
        return element.text
    if element.tag == qn("m:oMathPara"):
        return " ".join(f"$${formula}$$" for formula in _formulas(element))
    return _formula(element)


def _formula(element: BaseOxmlElement) -> str:
    """Return an inline formula between dollar signs, empty for anything else."""
    formula = latex(element) if element.tag == qn("m:oMath") else ""
    return f"${formula}$" if formula else ""


def _formulas(paragraph: BaseOxmlElement) -> Iterator[str]:
    """Yield the LaTeX of each line of a display formula that shows something."""
    return (
        formula
        for line in paragraph.iterchildren(qn("m:oMath"))
        if (formula := latex(line))
    )


def _value(element: BaseOxmlElement, path: str) -> str | None:
    """Return the `w:val` of the first element at a path of prefixed tags, if any."""
    found = element.find("/".join(qn(tag) for tag in path.split("/")))
    return None if found is None else found.get(qn("w:val"))


def _number(element: BaseOxmlElement, path: str) -> int | None:
    """Return the `w:val` integer of the first element at a path, if any."""
    value = _value(element, path)
    return None if value is None else int(value)


def _own_traits(element: BaseOxmlElement) -> _Traits:
    """Return the outline level and numbering set in the paragraph properties."""
    return _Traits(
        _number(element, "w:pPr/w:outlineLvl"),
        _value(element, "w:pPr/w:numPr/w:numId"),
        _number(element, "w:pPr/w:numPr/w:ilvl"),
    )


def _style_traits(styles: Sequence[BaseOxmlElement]) -> dict[str, _Traits]:
    """Return the traits of each style merged with those of the styles it is based on.

    A heading style name sets the outline level of its level. Each style is
    resolved once, and a chain of based-on styles that loops ends at the loop.
    """
    own = {_style_id(style): _declared_traits(style) for style in styles}
    parent = {
        _style_id(style): base
        for style in styles
        if (base := _value(style, "w:basedOn")) is not None
    }
    resolved: dict[str, _Traits] = {}
    for key in own:
        chain, end = _chain(key, own, parent, resolved)
        traits = resolved.get(end or "", _Traits())
        for link in reversed(chain):
            traits = resolved[link] = own[link].over(traits)
    return resolved


def _style_id(style: BaseOxmlElement) -> str:
    """Return the identifier of a style, empty if it has none."""
    return style.get(qn("w:styleId")) or ""


def _declared_traits(style: BaseOxmlElement) -> _Traits:
    """Return the traits a style sets itself, its heading name setting the outline."""
    name = (_value(style, "w:name") or "").lower()
    traits = _own_traits(style)
    return _Traits(
        HEADING_STYLES.get(name, traits.outline), traits.number, traits.level
    )


def _chain(
    key: str,
    own: dict[str, _Traits],
    parent: dict[str, str],
    resolved: dict[str, _Traits],
) -> tuple[list[str], str | None]:
    """Return the unresolved styles from a style up its based-on chain and the end.

    The chain ends at a resolved style, a missing style, the top or a loop.
    """
    chain: dict[str, None] = {}
    current: str | None = key
    while current in own and current not in resolved and current not in chain:
        chain[current] = None
        current = parent.get(current)
    return list(chain), current


def _numbering(document: WordDocument) -> BaseOxmlElement | None:
    """Return the numbering part of a document, if it has one."""
    return next(
        (
            relationship.target_part.element
            for relationship in document.part.rels.values()
            if relationship.reltype == RELATIONSHIP_TYPE.NUMBERING
            and not relationship.is_external
        ),
        None,
    )


def _list_definitions(numbering: BaseOxmlElement | None) -> dict[str, str]:
    """Return the abstract definition of each list the numbering part defines."""
    if numbering is None:
        return {}
    return {
        number.get(qn("w:numId")) or "": _value(number, ABSTRACT_NUMBER) or ""
        for number in numbering.findall(qn("w:num"))
    }


def _style_links(numbering: BaseOxmlElement | None) -> dict[str, str]:
    """Return the numbering style each linked abstract list definition takes."""
    if numbering is None:
        return {}
    return {
        abstract.get(qn(ABSTRACT_NUMBER)) or "": link
        for abstract in numbering.findall(qn("w:abstractNum"))
        if (link := _value(abstract, "w:numStyleLink")) is not None
    }


def _ordered_levels(numbering: BaseOxmlElement | None) -> dict[tuple[str, int], bool]:
    """Return whether each level of each abstract list definition is numbered."""
    if numbering is None:
        return {}
    return {
        (
            abstract.get(qn(ABSTRACT_NUMBER)) or "",
            int(level.get(qn("w:ilvl")) or 0),
        ): _numbered(level)
        for abstract in numbering.findall(qn("w:abstractNum"))
        for level in abstract.findall(qn("w:lvl"))
    }


def _overridden_levels(
    numbering: BaseOxmlElement | None,
) -> dict[tuple[str, int], bool]:
    """Return whether each level a list redefines in an override is numbered.

    An override that only restarts the numbering keeps the level of the
    definition.
    """
    if numbering is None:
        return {}
    return {
        (
            number.get(qn("w:numId")) or "",
            int(override.get(qn("w:ilvl")) or 0),
        ): _numbered(level)
        for number in numbering.findall(qn("w:num"))
        for override in number.findall(qn("w:lvlOverride"))
        if (level := override.find(qn("w:lvl"))) is not None
    }


def _numbered(level: BaseOxmlElement) -> bool:
    """Return whether the number format of a level definition shows a number."""
    return (
        _value(level, "w:numFmt") or DEFAULT_NUMBER_FORMAT
    ) not in UNNUMBERED_FORMATS


def _table(table: CT_Tbl, deadline: Deadline) -> Table:
    """Return every row of a table with the cells python-docx `row.cells` gives."""
    rows: list[tuple[str, ...]] = []
    row_above: _RowStarts = {}
    for row in table.tr_lst:
        deadline.check()
        cells, row_above = _row_cells(row, row_above)
        rows.append(tuple(cells))
    return Table(tuple(rows))


def _row_cells(row: CT_Row, row_above: _RowStarts) -> tuple[list[str], _RowStarts]:
    """Return the stripped cell texts of a row the way python-docx `row.cells` does.

    A cell spanning several grid columns repeats once per column. A vertical merge
    continuation repeats the cell that starts at its grid offset in the row above;
    `row_above` holds those cells already resolved, so a row costs work linear in
    its cells instead of walking up the table. The second value maps each grid
    offset where a cell of this row starts to its resolved text and span.
    """
    cells: list[str] = []
    starts: _RowStarts = {}
    offset = row.grid_before
    for tc in row.tc_lst:
        if tc.vMerge == ST_Merge.CONTINUE:
            if offset not in row_above:
                message = f"no cell above the merged cell at grid offset {offset}"
                raise ValueError(message)
            cell = row_above[offset]
        else:
            cell = (_cell_text(tc), tc.grid_span)
        starts[offset] = cell
        text, span = cell
        cells.extend([text] * span)
        offset += tc.grid_span
    return cells, starts


def _cell_text(tc: CT_Tc) -> str:
    """Return the stripped text of a cell, its paragraphs joined by line breaks.

    A cell keeps to one line in Markdown, so its formulas stay in its text.
    """
    return "\n".join(
        "".join(_inline(child) for child in paragraph) for paragraph in tc.p_lst
    ).strip()


def _validate_table_row_widths(document: WordDocument, deadline: Deadline) -> None:
    """Reject rows whose cells span more grid columns than the limit.

    python-docx yields a spanned cell once per grid column it spans, so the
    span sum bounds the size of `row.cells`.
    """
    for row in document.element.xpath(".//w:tr"):
        deadline.check()
        width = sum(cell.grid_span for cell in row.tc_lst)
        if width > MAX_TABLE_ROW_CELLS:
            raise _TableRowTooWideError
