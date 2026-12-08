# Copyright (c) 2026 Nikolai Zelensky
"""Extract the rows of a CSV file as one table."""

import csv
import io
from collections.abc import Generator, Iterator

from audiodoc.document_engine.blocks import Block, Table
from audiodoc.document_engine.errors.documents import CsvFieldTooLargeError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.text_encoding import decode_text

_FIELD_LIMIT_ERROR_PREFIX = "field larger than field limit"


def extract_csv(data: bytes, context: DocumentContext) -> Generator[Block]:
    """Yield a table of the rows with text, each cell stripped."""
    text = decode_text(data)
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows: list[tuple[str, ...]] = []
    for row in _read_rows(text, dialect):
        context.deadline.check()
        cells = tuple(cell.strip() for cell in row)
        if any(cells):
            rows.append(cells)
    if rows:
        yield Table(tuple(rows))


def _read_rows(
    text: str, dialect: type[csv.Dialect] | csv.Dialect
) -> Iterator[list[str]]:
    try:
        yield from csv.reader(io.StringIO(text), dialect)
    except csv.Error as error:
        if str(error).startswith(_FIELD_LIMIT_ERROR_PREFIX):
            raise CsvFieldTooLargeError from error
        raise
