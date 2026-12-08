# Copyright (c) 2026 Nikolai Zelensky
"""Build ZIP archives whose headers lie about their members."""

import io
import struct
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass

_END_RECORD = b"PK\x05\x06"
_CENTRAL_HEADER = b"PK\x01\x02"
_DIRECTORY_START_OFFSET = 16
_CENTRAL_HEADER_SIZE = 46
_CRC_OFFSET = 16
_COMPRESSED_SIZE_OFFSET = 20
_FILE_SIZE_OFFSET = 24
_NAME_LENGTH_OFFSET = 28
_LOCAL_METHOD_OFFSET = 8
_CENTRAL_METHOD_OFFSET = 10


@dataclass(frozen=True)
class ZipMember:
    """Describe one archive member and the sizes its central record declares."""

    name: str
    data: bytes
    compression: int = zipfile.ZIP_STORED
    declared_file_size: int | None = None
    declared_compress_size: int | None = None


def _central_records(payload: bytes | bytearray) -> Iterator[tuple[int, str]]:
    """Yield the position and member name of each central directory record."""
    end = payload.rfind(_END_RECORD)
    if end < 0:
        message = "the archive has no end of central directory record"
        raise AssertionError(message)
    (position,) = struct.unpack_from("<I", payload, end + _DIRECTORY_START_OFFSET)
    while payload[position : position + len(_CENTRAL_HEADER)] == _CENTRAL_HEADER:
        name_length, extra_length, comment_length = struct.unpack_from(
            "<HHH", payload, position + _NAME_LENGTH_OFFSET
        )
        name = position + _CENTRAL_HEADER_SIZE
        yield position, bytes(payload[name : name + name_length]).decode()
        position = name + name_length + extra_length + comment_length


def _first_record(payload: bytes | bytearray) -> int:
    """Return the position of the first central directory record."""
    for position, _ in _central_records(payload):
        return position
    message = "the archive has no central directory record"
    raise AssertionError(message)


def _named_record(payload: bytes | bytearray, member_name: str) -> int:
    """Return the position of the central directory record of one member."""
    for position, name in _central_records(payload):
        if name == member_name:
            return position
    message = f"ZIP member not found: {member_name}"
    raise AssertionError(message)


def lying_zip(members: list[ZipMember]) -> bytes:
    """Return a ZIP archive whose central records carry the declared sizes."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for member in members:
            archive.writestr(member.name, member.data, compress_type=member.compression)
    payload = bytearray(output.getvalue())
    for member, (position, _) in zip(
        members, list(_central_records(payload)), strict=True
    ):
        sizes_at = position + _COMPRESSED_SIZE_OFFSET
        compress_size, file_size = struct.unpack_from("<II", payload, sizes_at)
        if member.declared_compress_size is not None:
            compress_size = member.declared_compress_size
        if member.declared_file_size is not None:
            file_size = member.declared_file_size
        struct.pack_into("<II", payload, sizes_at, compress_size, file_size)
    return bytes(payload)


def relabeled_zip(name: str, raw: bytes, compression: int) -> bytes:
    """Return a one-member ZIP archive that claims raw stored bytes are compressed."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(name, raw, compress_type=zipfile.ZIP_STORED)
    payload = bytearray(output.getvalue())
    struct.pack_into("<H", payload, _LOCAL_METHOD_OFFSET, compression)
    central = _first_record(payload)
    struct.pack_into("<H", payload, central + _CENTRAL_METHOD_OFFSET, compression)
    return bytes(payload)


def lie_about_declared_size(data: bytes) -> bytes:
    """Change the central-directory size without changing member contents."""
    payload = bytearray(data)
    struct.pack_into("<I", payload, _first_record(payload) + _FILE_SIZE_OFFSET, 1)
    return bytes(payload)


def corrupt_archive_crc(data: bytes, member_name: str) -> bytes:
    """Corrupt one ZIP member CRC while preserving format detection."""
    payload = bytearray(data)
    payload[_named_record(payload, member_name) + _CRC_OFFSET] ^= 1
    return bytes(payload)
