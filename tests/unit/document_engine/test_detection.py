# Copyright (c) 2026 Nikolai Zelensky

"""Tests for document engine detection."""

import io
import zipfile

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from audiodoc.document_engine.detection import detect_format
from audiodoc.document_engine.detection.formats import (
    IMAGE_EXTENSIONS,
    SUPPORTED_FORMATS,
    extension_map,
)
from tests.support.zip_archives import relabeled_zip


@pytest.mark.parametrize(
    ("data", "filename", "expected"),
    [
        (b"%PDF-1.7 test", "document.pdf", "pdf"),
        (b"{\\rtf1 test}", "document.rtf", "rtf"),
        (b"AT&TFORM", "document.djvu", "djvu"),
        (b"Hello, world!", "document.txt", "txt"),
        (b"# Markdown", "document.md", "md"),
        (b"<html><body>hello</body></html>", "document.html", "html"),
        (b"\x89PNG\r\n\x1a\n", "image.png", None),
        (b"GIF89a", "image.gif", None),
        (b"\xff\xd8\xff", "image.jpg", None),
    ],
)
def test_detects_format_from_signature_and_extension(
    data: object, filename: object, expected: object
) -> None:
    assert detect_format(data, filename) == expected, (
        f"{filename!r} was not detected as {expected!r}"
    )


def test_detects_docx_by_zip_contents() -> None:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("word/document.xml", "<document />")

    expected_detect_format = "docx"
    assert detect_format(output.getvalue(), "renamed.bin") == expected_detect_format, (
        "a ZIP archive with word/document.xml was not detected as DOCX"
    )


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("budget-2019.xls", "xls"),
        ("legacy_export.bin", "ole"),
    ],
)
def test_detects_legacy_office_format_by_ole_signature(
    filename: str, expected: str
) -> None:
    data = bytes.fromhex("D0CF11E0A1B11AE1") + b"\x3e\x00\x03\x00\xfe\xff"
    assert detect_format(data, filename) == expected, (
        f"an OLE compound file named {filename!r} was not detected as {expected!r}"
    )


def test_exports_supported_document_formats() -> None:
    document_format = "pdf"
    assert document_format in SUPPORTED_FORMATS, "PDF is not a supported format"


def test_exports_image_extensions() -> None:
    image_extension = ".png"
    assert image_extension in IMAGE_EXTENSIONS, "PNG is not an image extension"


def test_exports_extension_map() -> None:
    expected_markdown = "md"
    assert extension_map["markdown"] == expected_markdown, (
        "the markdown extension does not map to md"
    )


def test_image_extension_check_still_precedes_file_signature() -> None:
    assert detect_format(b"%PDF-1.7 payload", "payload.png") is None, (
        "a PDF signature overrode the image extension"
    )


def test_signature_check_still_precedes_other_extension() -> None:
    expected_detect_format = "pdf"
    assert (
        detect_format(b"%PDF-1.7 payload", "payload.txt") == expected_detect_format
    ), "the text extension overrode the PDF signature"


def test_text_extension_mapping_is_preserved() -> None:
    expected_detect_format = "md"
    assert (
        detect_format(b"not really markdown", "payload.markdown")
        == expected_detect_format
    ), "the markdown extension was not mapped to md"


@given(
    data=st.one_of(
        st.binary(max_size=4096),
        st.binary(max_size=4094).map(lambda payload: b"PK" + payload),
    ),
    filename=st.one_of(st.none(), st.text(max_size=255)),
)
@settings(max_examples=200)
def test_detect_format_never_raises_for_random_bytes_and_names(
    data: bytes,
    filename: str | None,
) -> None:
    detected = detect_format(data, filename)

    assert detected is None or isinstance(detected, str), (
        f"detect_format returned {detected!r} instead of a format name or None"
    )


def test_mimetype_member_is_read_with_a_fixed_200_byte_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", b"0" * (4 * 1024 * 1024))

    original_read = zipfile.ZipExtFile.read
    requested_sizes = []

    def tracked_read(self: zipfile.ZipExtFile, n: int = -1) -> bytes:
        requested_sizes.append(n)
        return original_read(self, n)

    monkeypatch.setattr(zipfile.ZipExtFile, "read", tracked_read)
    detect_format(output.getvalue(), "unknown.zip")

    expected_sizes = [200]
    assert requested_sizes == expected_sizes, "mimetype was read without a limit"


@pytest.mark.parametrize(
    ("raw", "compression"),
    [
        (b"\xff" * 27, zipfile.ZIP_DEFLATED),
        (b"\x09\x04\x05\x00" + b"\xfe" * 31, zipfile.ZIP_LZMA),
    ],
    ids=["deflate", "lzma"],
)
def test_ignores_zip_with_corrupt_mimetype_member(raw: bytes, compression: int) -> None:
    data = relabeled_zip("mimetype", raw, compression)

    assert detect_format(data, "scan-0417.bin") is None, (
        "a corrupt mimetype member escaped ZIP detection"
    )


def test_detects_text_with_character_cut_at_probe_boundary() -> None:
    data = ("q" * 4095 + "ж" + "Отчёт за квартал").encode()

    expected_format = "txt"
    assert detect_format(data, "README") == expected_format, (
        "a character cut at the probe boundary rejected UTF-8 text"
    )


def test_detects_windows_1251_text_without_extension() -> None:
    data = "Итоги года: план выполнен".encode("cp1251")
    expected_format = "txt"
    assert detect_format(data, "summary") == expected_format, (
        "windows-1251 text without an extension was not detected as text"
    )
