# Copyright (c) 2026 Nikolai Zelensky
"""Build ZIP archives whose headers lie about their members."""

import io
import struct
import zipfile
from dataclasses import dataclass

_CENTRAL_HEADER = b"PK\x01\x02"
_COMPRESSED_SIZE_OFFSET = 20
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


def lying_zip(members: list[ZipMember]) -> bytes:
    """Return a ZIP archive whose central records carry the declared sizes."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for member in members:
            archive.writestr(member.name, member.data, compress_type=member.compression)
    payload = bytearray(output.getvalue())
    position = payload.find(_CENTRAL_HEADER)
    for member in members:
        sizes_at = position + _COMPRESSED_SIZE_OFFSET
        compress_size, file_size = struct.unpack_from("<II", payload, sizes_at)
        if member.declared_compress_size is not None:
            compress_size = member.declared_compress_size
        if member.declared_file_size is not None:
            file_size = member.declared_file_size
        struct.pack_into("<II", payload, sizes_at, compress_size, file_size)
        position = payload.find(_CENTRAL_HEADER, position + len(_CENTRAL_HEADER))
    return bytes(payload)


def relabeled_zip(name: str, raw: bytes, compression: int) -> bytes:
    """Return a one-member ZIP archive that claims raw stored bytes are compressed."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(name, raw, compress_type=zipfile.ZIP_STORED)
    payload = bytearray(output.getvalue())
    struct.pack_into("<H", payload, _LOCAL_METHOD_OFFSET, compression)
    central = payload.find(_CENTRAL_HEADER)
    struct.pack_into("<H", payload, central + _CENTRAL_METHOD_OFFSET, compression)
    return bytes(payload)
