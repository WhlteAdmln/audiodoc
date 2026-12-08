# Copyright (c) 2026 Nikolai Zelensky
"""Isolated tests for the PDF extractor (A4 stage)."""

import math
from itertools import islice
from types import SimpleNamespace

import pymupdf
import pytest

import audiodoc.document_engine.extractors.pdf as pdf_module
from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph, Section, SectionKind
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.pdf import extract_pdf
from audiodoc.document_engine.limits import MAX_DOCUMENT_PAGES
from tests.support.document_engine.builders import create_pdf
from tests.support.document_engine.pymupdf_documents import FakeDocument, FakePage


@pytest.fixture(name="ocr_page")
def fixture_ocr_page(monkeypatch: pytest.MonkeyPatch) -> FakePage:
    """Open a one-page PDF without a text layer whose OCR returns padded text."""
    page = FakePage()
    document = FakeDocument([page])
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)
    monkeypatch.setattr(
        pdf_module,
        "extract_image_text",
        lambda _image_data, **_kwargs: " OCR result ",
    )
    return page


def _blocks(data: bytes) -> list[Block]:
    return list(extract_pdf(data, DocumentContext(Deadline(10), "scan.pdf")))


def test_pdf_extracts_existing_text_layer() -> None:
    blocks = _blocks(create_pdf())

    expected_blocks: list[Block] = [
        Section(SectionKind.PAGE, "1"),
        Paragraph("PDF document test"),
    ]
    assert blocks == expected_blocks, "the text layer and its page section were lost"


@pytest.mark.usefixtures("ocr_page")
def test_pdf_uses_ocr_for_page_without_text_layer() -> None:
    blocks = _blocks(b"fake-pdf")

    expected_blocks: list[Block] = [
        Section(SectionKind.PAGE, "1"),
        Paragraph("OCR result"),
    ]
    assert blocks == expected_blocks, "a page without a text layer was not recognized"


def test_pdf_renders_page_without_text_layer_at_default_dpi(
    ocr_page: FakePage,
) -> None:
    _blocks(b"fake-pdf")

    expected_render_arguments = {"dpi": 200, "alpha": False}
    assert ocr_page.render_arguments == expected_render_arguments, (
        "an A4 page must be rendered at the default DPI"
    )


def test_pdf_skips_ocr_for_a_blank_page(monkeypatch: pytest.MonkeyPatch) -> None:
    document = FakeDocument([FakePage("Глава 3"), FakePage(drawn=False)])
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)
    monkeypatch.setattr(
        pdf_module,
        "extract_image_text",
        lambda _image_data, **_kwargs: "распознано",
    )

    blocks = _blocks(b"%PDF-separator")

    expected_blocks: list[Block] = [
        Section(SectionKind.PAGE, "1"),
        Paragraph("Глава 3"),
    ]
    assert blocks == expected_blocks, "a blank page was sent to OCR"


def test_pdf_reads_a_blank_page_too_large_for_ocr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blank = FakePage(drawn=False)
    blank.rect = SimpleNamespace(width=1000 * 72, height=1000 * 72)
    document = FakeDocument([blank, FakePage("Anhang B")])
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)

    blocks = _blocks(b"%PDF-giant-blank")

    expected_blocks: list[Block] = [
        Section(SectionKind.PAGE, "2"),
        Paragraph("Anhang B"),
    ]
    assert blocks == expected_blocks, "a blank oversized page rejected the document"


def test_pdf_reads_no_page_after_the_blocks_it_has_yielded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    second = FakePage()
    document = FakeDocument([FakePage(), second])
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)
    monkeypatch.setattr(
        pdf_module,
        "extract_image_text",
        lambda _image_data, **_kwargs: "Скан 4",
    )
    blocks = extract_pdf(b"%PDF-lazy", DocumentContext(Deadline(10), "lazy.pdf"))

    list(islice(blocks, 2))

    assert second.render_arguments is None, "the next page was read before it was due"


def test_pdf_rejects_too_many_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    document = FakeDocument([], page_count=MAX_DOCUMENT_PAGES + 1)
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)

    with pytest.raises(DocumentRejectedError) as error:
        _blocks(b"fake-pdf")

    expected_message = "\u0412 PDF слишком много страниц"
    assert str(error.value) == expected_message, (
        "a PDF over the page limit must be rejected"
    )


def test_pdf_reduces_render_dpi_for_oversized_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = FakePage()
    page.rect = SimpleNamespace(width=200 * 72, height=200 * 72)
    document = FakeDocument([page])
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)
    monkeypatch.setattr(
        pdf_module,
        "extract_image_text",
        lambda _image_data, **_kwargs: "Скан 7",
    )
    _blocks(b"%PDF-oversized")
    expected_render_arguments = {"dpi": 31, "alpha": False}
    assert page.render_arguments == expected_render_arguments, (
        "an oversized page must be rendered at the reduced DPI"
    )


def test_pdf_rejects_page_that_cannot_fit_even_at_minimum_dpi(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = FakePage()
    page.rect = SimpleNamespace(width=1000 * 72, height=1000 * 72)
    document = FakeDocument([page])
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)
    with pytest.raises(DocumentRejectedError) as error:
        _blocks(b"%PDF-giant")
    expected_message = "Страница PDF слишком велика для безопасного OCR"
    assert str(error.value) == expected_message, (
        "a page too large for the minimum DPI must be rejected"
    )


@pytest.mark.parametrize(
    ("width", "height"),
    [(0.0, 841.89), (595.276, -12.5), (math.nan, 400.0), (300.0, math.inf)],
    ids=["zero-width", "negative-height", "nan-width", "infinite-height"],
)
def test_pdf_rejects_a_page_with_an_invalid_size(
    monkeypatch: pytest.MonkeyPatch, width: float, height: float
) -> None:
    page = FakePage()
    page.rect = SimpleNamespace(width=width, height=height)
    document = FakeDocument([page])
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)

    with pytest.raises(DocumentRejectedError) as error:
        _blocks(b"%PDF-bent")

    expected_message = "Размер страницы PDF некорректен"
    assert str(error.value) == expected_message, "an invalid page size was accepted"


def test_pdf_refuses_an_encrypted_document_without_its_password() -> None:
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "Vertraulich 31")
    data = document.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="Eigner-5", user_pw="Leser-9"
    )
    document.close()

    with pytest.raises(ValueError, match="encrypted") as error:
        _blocks(data)

    expected_message = "document closed or encrypted"
    assert str(error.value) == expected_message, "an encrypted PDF was read"


def test_pdf_reads_an_encrypted_document_with_an_empty_user_password() -> None:
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "Geheim 77")
    data = document.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="Besitzer-3", user_pw=""
    )
    document.close()

    blocks = _blocks(data)

    expected_blocks: list[Block] = [
        Section(SectionKind.PAGE, "1"),
        Paragraph("Geheim 77"),
    ]
    assert blocks == expected_blocks, "a PDF that opens without a password lost text"


def test_pdf_raises_a_file_data_error_for_damaged_bytes() -> None:
    data = b"%PDF-1.7\n%\xe2\xe3 broken trailer 0 obj"

    with pytest.raises(pymupdf.FileDataError) as error:
        _blocks(data)

    expected_message = "Failed to open stream"
    assert str(error.value) == expected_message, "damaged PDF bytes were opened"
