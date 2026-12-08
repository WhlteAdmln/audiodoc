# Copyright (c) 2026 Nikolai Zelensky
"""Rewrite and corrupt members of ZIP-based documents."""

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


def corrupt_archive_crc(data: bytes, member_name: str) -> bytes:
    """Corrupt one ZIP member CRC while preserving format detection."""
    corrupted = bytearray(data)
    end_record = data.rfind(b"PK\x05\x06")
    if end_record < 0:
        message = "the archive has no end of central directory record"
        raise AssertionError(message)
    position = int.from_bytes(data[end_record + 16 : end_record + 20], "little")

    expected_data = b"PK\x01\x02"
    while data[position : position + 4] == expected_data:
        name_length = int.from_bytes(data[position + 28 : position + 30], "little")
        extra_length = int.from_bytes(data[position + 30 : position + 32], "little")
        comment_length = int.from_bytes(data[position + 32 : position + 34], "little")
        name = data[position + 46 : position + 46 + name_length].decode("utf-8")
        if name == member_name:
            corrupted[position + 16] ^= 1
            return bytes(corrupted)
        position += 46 + name_length + extra_length + comment_length

    message = f"ZIP member not found: {member_name}"
    raise AssertionError(message)
