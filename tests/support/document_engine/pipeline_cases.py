# Copyright (c) 2026 Nikolai Zelensky
"""Format cases of the Document Engine pipeline tests."""

import pytest

from tests.support.document_engine.builders import (
    create_docx,
    create_epub,
    create_fb2,
    create_odp,
    create_ods,
    create_odt,
    create_pdf,
    create_pptx,
    create_xlsx,
)
from tests.support.document_engine.extractor_matrix import MATRIX

TOLERANT_FORMATS = frozenset({"txt", "md", "csv", "html", "rtf"})


TEXT_CASES = (
    (b"Hello! This is a TXT test.", "test.txt", "txt", "TXT test"),
    (
        b"# Test Markdown\n\nDocument engine works!",
        "test.md",
        "md",
        "Document engine",
    ),
    (
        b"<html><body><h1>Hello</h1><p>HTML test</p></body></html>",
        "test.html",
        "html",
        "HTML test",
    ),
    (
        b"<?xml version='1.0'?><root><item>XML test</item></root>",
        "test.xml",
        "xml",
        "XML test",
    ),
    (b"Name,Value\nDocument engine,Works!\n", "test.csv", "csv", "Document engine"),
    (b"{\\rtf1 RTF test}", "test.rtf", "rtf", "RTF test"),
)


OFFICE_CASES = (
    (create_docx, "test.docx", "docx", "Document engine works!"),
    (create_xlsx, "test.xlsx", "xlsx", "Document engine"),
    (create_pptx, "test.pptx", "pptx", "Document engine works!"),
    (create_odt, "test.odt", "odt", "Document engine works!"),
    (create_ods, "test.ods", "ods", "Document engine"),
    (create_odp, "test.odp", "odp", "Document engine works!"),
    (create_epub, "test.epub", "epub", "Document engine works!"),
    (create_fb2, "test.fb2", "fb2", "Document engine works!"),
    (create_pdf, "test.pdf", "pdf", "PDF document test"),
)


FORMAT_ROWS = tuple(
    pytest.param(filetype, extension, builder, id=filetype)
    for filetype, extension, builder, _text in MATRIX
)


TOLERANT_ROWS = tuple(row for row in FORMAT_ROWS if row.id in TOLERANT_FORMATS)


STRICT_ROWS = tuple(row for row in FORMAT_ROWS if row.id not in TOLERANT_FORMATS)
