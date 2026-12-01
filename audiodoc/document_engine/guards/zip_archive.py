# Copyright (c) 2026 Nikolai Zelensky
"""Validate ZIP containers before processing untrusted documents."""

import copy
import io
import lzma
import stat
import zipfile
import zlib
from pathlib import PureWindowsPath

from audiodoc.document_engine.limits import (
    MAX_ARCHIVE_COMPRESSION_RATIO,
    MAX_ARCHIVE_FILE_SIZE,
    MAX_ARCHIVE_FILES,
    MAX_ARCHIVE_UNPACKED_SIZE,
    READ_CHUNK_SIZE,
)

NULL_CHARACTER = "\x00"
PARENT_DIRECTORY_PART = ".."
# Errors that reading a corrupt ZIP archive or member can raise.
ZIP_READ_ERRORS = (
    zipfile.BadZipFile,
    EOFError,
    OSError,
    RuntimeError,
    lzma.LZMAError,
    zlib.error,
)
_ZIP_LOCAL_FILE_SIGNATURE = b"PK\x03\x04"
_NESTED_ARCHIVE_SIGNATURES = (
    _ZIP_LOCAL_FILE_SIGNATURE,
    b"PK\x05\x06",
    b"PK\x07\x08",
)
# Office stores the package of a native chart or an embedded object here.
_EMBEDDED_PACKAGE_FOLDER = "embeddings"
_EMBEDDED_PACKAGE_SUFFIXES = (".docx", ".docm", ".xlsx", ".xlsm", ".pptx", ".pptm")


class _InvalidZipContainerError(ValueError):
    """Raised when the input is not a valid ZIP container."""

    def __init__(self) -> None:
        """Initialize the validation error."""
        super().__init__("Invalid ZIP container")


class _CorruptZipArchiveError(ValueError):
    """Raised when the ZIP archive is corrupted."""

    def __init__(self) -> None:
        """Initialize the validation error."""
        super().__init__("Corrupt ZIP archive")


class _ArchiveUnpackedSizeLimitError(ValueError):
    """Raised when the total unpacked archive size exceeds its limit."""

    def __init__(self) -> None:
        """Initialize the validation error."""
        super().__init__("Total unpacked archive size exceeds the limit")


def validate_zip_archive(data: bytes) -> None:
    """Validate ZIP entries, paths, sizes, compression, and integrity."""
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise _InvalidZipContainerError

    try:
        _validate_zip_bytes(data)

    except ZIP_READ_ERRORS as error:
        raise _CorruptZipArchiveError from error


def _validate_zip_bytes(data: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        _validate_archive_entries(archive)


def _validate_archive_entries(archive: zipfile.ZipFile) -> None:
    files = archive.infolist()
    if len(files) > MAX_ARCHIVE_FILES:
        message = f"Too many files in archive: {len(files)}"
        raise ValueError(message)

    total_unpacked_size = 0
    for item in files:
        declared_size = _validate_archive_entry(item, total_unpacked_size)
        actual_size = _read_archive_member(
            archive,
            item,
            total_unpacked_size,
        )
        if actual_size != declared_size:
            message = f"Declared file size does not match actual size: {item.filename}"
            raise ValueError(message)

        total_unpacked_size += actual_size


def _validate_archive_entry(
    item: zipfile.ZipInfo,
    total_unpacked_size: int,
) -> int:
    _validate_entry_path(item)
    _validate_entry_kind(item)
    _validate_declared_entry_size(item, total_unpacked_size)
    return item.file_size


def _validate_entry_path(item: zipfile.ZipInfo) -> None:
    """Reject an empty, absolute, drive-qualified or parent-relative member path."""
    original_name = item.orig_filename
    normalized_name = original_name.replace("\\", "/")

    if (
        not original_name
        or NULL_CHARACTER in original_name
        or normalized_name.startswith("/")
        or PureWindowsPath(original_name).drive
        or PARENT_DIRECTORY_PART in normalized_name.split("/")
    ):
        message = f"Unsafe ZIP member path: {item.filename}"
        raise ValueError(message)


def _validate_entry_kind(item: zipfile.ZipInfo) -> None:
    """Reject a symbolic link or a nested ZIP archive member."""
    if stat.S_ISLNK(item.external_attr >> 16):
        message = f"ZIP symbolic links are not allowed: {item.filename}"
        raise ValueError(message)

    if item.filename.lower().endswith(".zip"):
        message = f"Nested ZIP archives are not allowed: {item.filename}"
        raise ValueError(message)


def _validate_declared_entry_size(
    item: zipfile.ZipInfo,
    total_unpacked_size: int,
) -> None:
    """Reject a member whose declared size or compression ratio is too high."""
    if item.file_size > MAX_ARCHIVE_FILE_SIZE:
        message = f"File inside archive is too large: {item.filename}"
        raise ValueError(message)

    new_total_size = total_unpacked_size + item.file_size
    if new_total_size > MAX_ARCHIVE_UNPACKED_SIZE:
        raise _ArchiveUnpackedSizeLimitError

    if item.file_size > 0:
        if item.compress_size == 0:
            message = f"Suspicious compressed file size: {item.filename}"
            raise ValueError(message)

        ratio = item.file_size / item.compress_size
        if ratio > MAX_ARCHIVE_COMPRESSION_RATIO:
            message = f"Suspicious compression ratio: {item.filename}"
            raise ValueError(message)


def _read_archive_member(
    archive: zipfile.ZipFile,
    item: zipfile.ZipInfo,
    total_unpacked_size: int,
) -> int:
    """Read a member with an independent actual-size limit."""
    probe_info = copy.copy(item)
    probe_info.file_size = MAX_ARCHIVE_FILE_SIZE + 1
    actual_size = 0

    with archive.open(probe_info) as member:
        prefix = member.read(4)

        if prefix in _NESTED_ARCHIVE_SIGNATURES and not (
            prefix == _ZIP_LOCAL_FILE_SIGNATURE and _is_embedded_office_package(item)
        ):
            message = f"Nested ZIP archive detected: {item.filename}"
            raise ValueError(message)

        actual_size = len(prefix)
        _validate_actual_member_size(item, actual_size, total_unpacked_size)

        while True:
            remaining = MAX_ARCHIVE_FILE_SIZE + 1 - actual_size
            chunk = member.read(min(READ_CHUNK_SIZE, remaining))
            if not chunk:
                break

            actual_size += len(chunk)
            _validate_actual_member_size(item, actual_size, total_unpacked_size)

    return actual_size


def _is_embedded_office_package(item: zipfile.ZipInfo) -> bool:
    """Tell whether a member is an Office package in an embeddings folder."""
    folders = item.filename.split("/")[:-1]
    return (
        bool(folders)
        and folders[-1] == _EMBEDDED_PACKAGE_FOLDER
        and item.filename.lower().endswith(_EMBEDDED_PACKAGE_SUFFIXES)
    )


def _validate_actual_member_size(
    item: zipfile.ZipInfo,
    actual_size: int,
    total_unpacked_size: int,
) -> None:
    if actual_size > MAX_ARCHIVE_FILE_SIZE:
        message = f"Actual ZIP member size exceeds the limit: {item.filename}"
        raise ValueError(message)

    if total_unpacked_size + actual_size > MAX_ARCHIVE_UNPACKED_SIZE:
        raise _ArchiveUnpackedSizeLimitError

    if actual_size > item.compress_size * MAX_ARCHIVE_COMPRESSION_RATIO:
        message = f"Actual ZIP compression ratio is too high: {item.filename}"
        raise ValueError(message)
