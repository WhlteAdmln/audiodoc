# Copyright (c) 2026 Nikolai Zelensky
"""Rewrite members of ZIP-based documents."""

import zipfile
from io import BytesIO


def replace_member(data: bytes, name: str, content: bytes) -> bytes:
    """Return a copy of a ZIP archive with one member replaced."""
    output = BytesIO()
    with (
        zipfile.ZipFile(BytesIO(data)) as source,
        zipfile.ZipFile(output, "w") as target,
    ):
        for item in source.infolist():
            member = content if item.filename == name else source.read(item)
            target.writestr(item, member)
    return output.getvalue()


def rewrite_archive(
    data: bytes,
    *,
    member_name: str | None = None,
    old_text: bytes | None = None,
    new_text: bytes,
) -> bytes:
    """Rewrite one archive member or replace text in archive members."""
    with zipfile.ZipFile(BytesIO(data)) as source:
        names = source.namelist()
    if member_name is not None and member_name in names:
        return replace_member(data, member_name, new_text)
    replacements = 0
    output = BytesIO()
    with (
        zipfile.ZipFile(BytesIO(data)) as source,
        zipfile.ZipFile(output, "w") as target,
    ):
        for member in source.infolist():
            payload = source.read(member.filename)
            if old_text is not None:
                replacements += payload.count(old_text)
                payload = payload.replace(old_text, new_text)
            target.writestr(member, payload)
    if replacements == 0:
        message = "nothing was rewritten in the archive"
        raise AssertionError(message)
    return output.getvalue()
