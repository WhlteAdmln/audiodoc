# Copyright (c) 2026 Nikolai Zelensky

"""Tests for document engine extractors."""

import pytest

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.extractors import BLOCK_REGISTRY, REGISTRY
from audiodoc.document_engine.extractors.base import DocumentContext
from tests.support.document_engine.extractor_matrix import MATRIX


def test_matrix_lists_each_format_once() -> None:
    matrix_formats = [row[0] for row in MATRIX]
    duplicates = sorted(
        {kind for kind in matrix_formats if matrix_formats.count(kind) > 1}
    )

    expected_empty: list[str] = []
    assert duplicates == expected_empty, "the matrix lists a format more than once"


def test_registered_formats_have_matrix_rows() -> None:
    matrix_formats = {row[0] for row in MATRIX}

    registered = set(REGISTRY) | set(BLOCK_REGISTRY)

    assert registered == matrix_formats, "the matrix rows differ from the registry"


def test_registry_contains_all_supported_document_formats() -> None:
    expected_formats = {
        "pdf",
        "docx",
        "xlsx",
        "pptx",
        "epub",
        "fb2",
        "djvu",
        "odt",
        "ods",
        "odp",
        "txt",
        "md",
        "csv",
        "html",
        "xml",
        "rtf",
    }

    registered = set(REGISTRY) | set(BLOCK_REGISTRY)

    assert registered == expected_formats, "the registry formats changed"


def test_registry_reads_markdown_as_plain_text() -> None:
    assert REGISTRY["txt"] is REGISTRY["md"], "Markdown has its own extractor"


def test_odf_registry_entries_dispatch_to_the_correct_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []

    def fake_extract_odf(
        data: object,
        filetype: object,
        _context: object,
    ) -> object:
        calls.append((data, filetype))
        return iter(())

    monkeypatch.setattr(
        "audiodoc.document_engine.extractors.extract_odf",
        fake_extract_odf,
    )

    for kind in ("odt", "ods", "odp"):
        BLOCK_REGISTRY[kind](b"odf", DocumentContext(Deadline(10), "plan.odf"))

    expected = [(b"odf", "odt"), (b"odf", "ods"), (b"odf", "odp")]
    assert calls == expected, "each ODF registry entry must pass its own file type"
