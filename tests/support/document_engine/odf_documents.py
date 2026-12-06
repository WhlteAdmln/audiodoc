# Copyright (c) 2026 Nikolai Zelensky
"""ODF loading and rewriting helpers for extractor tests."""

import io
import zipfile

from odf.opendocument import load as load_odf


def load_document(data: bytes) -> object:
    """Load an ODF document from bytes."""
    return load_odf(io.BytesIO(data))


def replace_member(data: bytes, name: str, content: bytes) -> bytes:
    """Return a copy of an ODF package with one member replaced."""
    output = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as source,
        zipfile.ZipFile(output, "w") as target,
    ):
        for item in source.infolist():
            member = content if item.filename == name else source.read(item)
            target.writestr(item, member)
    return output.getvalue()
