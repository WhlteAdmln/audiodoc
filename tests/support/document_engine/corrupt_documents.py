# Copyright (c) 2026 Nikolai Zelensky
"""Malformed documents that keep their detected format."""

from types import MappingProxyType

from audiodoc.core.errors import BackendError
from tests.support.document_engine.archive_rewrites import rewrite_archive
from tests.support.document_engine.extractor_matrix import Builder
from tests.support.document_engine.zip_archives import corrupt_archive_crc

PRIVATE_DETAIL = "PRIVATE_PARSER_DETAIL"


ARCHIVE_CORRUPT_MEMBERS = MappingProxyType(
    {
        "docx": "word/document.xml",
        "xlsx": "xl/workbook.xml",
        "pptx": "ppt/presentation.xml",
        "epub": "META-INF/container.xml",
        "odt": "content.xml",
        "ods": "content.xml",
        "odp": "content.xml",
    }
)


def corrupt_document(filetype: str, builder: Builder) -> bytes:
    """Create malformed input while preserving format detection."""
    if filetype in {"odt", "ods", "odp"}:
        return corrupt_archive_crc(
            builder(),
            ARCHIVE_CORRUPT_MEMBERS[filetype],
        )
    if filetype in ARCHIVE_CORRUPT_MEMBERS:
        return rewrite_archive(
            builder(),
            member_name=ARCHIVE_CORRUPT_MEMBERS[filetype],
            new_text=f"<broken>{PRIVATE_DETAIL}".encode(),
        )
    pdf_type = "pdf"
    if filetype == pdf_type:
        return f"%PDF-1.7\n{PRIVATE_DETAIL}".encode()
    djvu_type = "djvu"
    if filetype == djvu_type:
        return b"AT&TFORM\x00\x00\x00\x04BAD!"
    return {
        "fb2": f"<FictionBook><body><p>{PRIVATE_DETAIL}".encode(),
        "xml": f"<?xml version='1.0'?><root>{PRIVATE_DETAIL}".encode(),
        "txt": b"\xffbroken",
        "md": b"\xffbroken",
        "csv": b'"unterminated,\xff\n',
        "html": b"<html><body><p>broken",
        "rtf": b"{\\rtf1\\ansi broken \xff}",
    }[filetype]


def leaked_details(error: BackendError) -> list[str]:
    """Return the parser details or traceback markers a public error exposes."""
    texts = (str(error), getattr(error, "public_message", ""))
    markers = (PRIVATE_DETAIL, "Traceback")
    return [marker for marker in markers for text in texts if marker in text]
