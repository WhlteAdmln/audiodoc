# Copyright (c) 2026 Nikolai Zelensky
"""Documents of every format that contain Cyrillic text and an emoji."""

from types import MappingProxyType

import pymupdf

from tests.support.document_engine.archive_rewrites import rewrite_archive
from tests.support.document_engine.extractor_matrix import Builder

UNICODE_TEXT = "Привет 😀"


ARCHIVE_TEXT = MappingProxyType(
    {
        "docx": "DOCX test",
        "xlsx": "Document engine",
        "pptx": "PPTX test",
        "epub": "EPUB test",
        "odt": "ODT test",
        "ods": "Document engine",
        "odp": "ODP test",
    }
)


def _pdf_with_unicode_actual_text(data: bytes) -> bytes:
    """Add Unicode ActualText to a PDF content stream."""
    document = pymupdf.open(stream=data, filetype="pdf")
    encoded = UNICODE_TEXT.encode("utf-16-be").hex().upper().encode("ascii")
    prefix = b"/Span << /ActualText <FEFF" + encoded + b">>> BDC\n"
    updated = False
    for page in document:
        for xref in page.get_contents():
            content = document.xref_stream(xref)
            if content is not None:
                document.update_stream(xref, prefix + content + b"\nEMC\n")
                updated = True
    result = document.tobytes()
    document.close()
    if not updated:
        message = "the PDF has no content stream"
        raise AssertionError(message)
    return result


def unicode_document(filetype: str, builder: Builder) -> bytes:
    """Create a document containing Cyrillic text and an emoji."""
    data = builder()
    pdf_type = "pdf"
    if filetype == pdf_type:
        return _pdf_with_unicode_actual_text(data)
    djvu_type = "djvu"
    if filetype == djvu_type:
        return data
    if filetype in ARCHIVE_TEXT:
        return rewrite_archive(
            data,
            old_text=ARCHIVE_TEXT[filetype].encode("utf-8"),
            new_text=UNICODE_TEXT.encode("utf-8"),
        )
    rtf_type = "rtf"
    if filetype == rtf_type:
        return data.replace(b"RTF test", UNICODE_TEXT.encode("utf-8"))

    old_text = {
        "txt": b"TXT test",
        "md": b"Markdown test",
        "csv": b"Document engine",
        "html": b"HTML test",
        "xml": b"XML test",
        "fb2": b"FB2 test",
    }[filetype]
    if old_text not in data:
        message = f"the {filetype} sample does not contain {old_text!r}"
        raise AssertionError(message)
    return data.replace(old_text, UNICODE_TEXT.encode("utf-8"))
