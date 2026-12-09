# Copyright (c) 2026 Nikolai Zelensky

"""Tests for document engine pipeline_module."""

from __future__ import annotations

import logging
import zipfile
from types import SimpleNamespace
from typing import TYPE_CHECKING, Never

import pytest

from audiodoc.core.deadline import DeadlineExceededError
from audiodoc.core.errors import BackendError, PayloadTooLargeError
from audiodoc.document_engine import pipeline as pipeline_module
from audiodoc.document_engine.errors.documents import (
    DocumentRejectedError,
    ProcessingTimeoutError,
    UnsupportedFormatError,
)
from audiodoc.document_engine.extractors import pdf as pdf_module
from audiodoc.document_engine.pipeline import process_document_sync
from tests.support.document_engine.block_extractors import RecordingExtractor
from tests.support.document_engine.builders import (
    create_docx,
    create_docx_with_embedded_workbook,
    create_long_pptx,
    create_pptx,
)
from tests.support.document_engine.corrupt_documents import (
    corrupt_document,
    leaked_details,
)
from tests.support.document_engine.djvu_text_layer import (
    prepare_djvu,
    prepare_djvu_pages,
)
from tests.support.document_engine.document_payloads import RecordingPayload
from tests.support.document_engine.document_uploads import (
    clean_rejection,
    post_document,
    track_upload_files,
    upload_state,
)
from tests.support.document_engine.extractor_matrix import MATRIX, Builder
from tests.support.document_engine.hostile_documents import (
    LIMITED_ZIP_ATTACKS,
    XML_ATTACKS,
    ZIP_ATTACKS,
    make_zip,
)
from tests.support.document_engine.pipeline_cases import (
    FORMAT_ROWS,
    OFFICE_CASES,
    STRICT_ROWS,
    TEXT_CASES,
    TOLERANT_ROWS,
)
from tests.support.document_engine.pymupdf_documents import (
    FakeDocument,
    FakePage,
    HugePdfPage,
)
from tests.support.document_engine.server import fixture_document_url
from tests.support.document_engine.unicode_documents import (
    UNICODE_TEXT,
    unicode_document,
)
from tests.support.document_engine.zip_archives import relabeled_zip

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["fixture_document_url"]


@pytest.mark.asyncio
@pytest.mark.parametrize("attack", ZIP_ATTACKS)
async def test_rejects_zip_abuse_cleanly_and_removes_upload(
    attack: str,
    document_url: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        pipeline_module,
        "detect_format",
        lambda _data, _filename: "docx",
    )
    opened = track_upload_files(monkeypatch, tmp_path)
    status, payload = await post_document(
        document_url,
        make_zip(attack, monkeypatch),
        "malicious.docx",
    )

    outcome = (status, payload, upload_state(opened, tmp_path))
    expected = clean_rejection("Документ содержит повреждённый или недопустимый архив")
    assert outcome == expected, f"the {attack} archive was not rejected cleanly"


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", XML_ATTACKS, ids=["billion_laughs", "xxe"])
async def test_rejects_xml_entity_attacks_cleanly_and_removes_upload(
    payload: bytes,
    document_url: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        pipeline_module,
        "detect_format",
        lambda _data, _filename: "xml",
    )
    opened = track_upload_files(monkeypatch, tmp_path)
    status, result = await post_document(document_url, payload, "attack.xml")

    outcome = (status, result, upload_state(opened, tmp_path))
    expected = clean_rejection("XML содержит запрещённые конструкции")
    assert outcome == expected, "an XML entity attack was not rejected cleanly"


@pytest.mark.parametrize("attack", LIMITED_ZIP_ATTACKS)
def test_rejects_archive_over_a_limit(
    attack: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = make_zip(attack, monkeypatch)

    with pytest.raises(DocumentRejectedError) as caught:
        process_document_sync(data, "smeta-2026.docx")

    expected_message = "Документ содержит повреждённый или недопустимый архив"
    assert caught.value.public_message == expected_message, (
        f"the {attack} archive was not rejected"
    )


def test_rejects_huge_pdf_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        pipeline_module,
        "detect_format",
        lambda _data, _filename: "pdf",
    )
    monkeypatch.setattr(
        pdf_module.pymupdf,
        "open",
        lambda **_kwargs: FakeDocument([HugePdfPage()]),
    )

    with pytest.raises(DocumentRejectedError) as caught:
        process_document_sync(b"%PDF-1.7 huge-page", "plan-etazha.pdf")

    expected_message = "Страница PDF слишком велика для безопасного OCR"
    assert caught.value.public_message == expected_message, (
        "a huge PDF page was not rejected"
    )


@pytest.mark.parametrize(
    ("filetype", "extension", "builder", "expected_text"),
    MATRIX,
    ids=[row[0] for row in MATRIX],
)
def test_extracts_registered_format_from_valid_sample(
    filetype: str,
    extension: str,
    builder: Builder,
    expected_text: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepare_djvu(filetype, monkeypatch)

    result = process_document_sync(builder(), f"sample{extension}")

    outcome = (result["format"], expected_text in result["text"])
    expected = (filetype, True)
    assert outcome == expected, f"the valid {filetype} sample was not extracted"


@pytest.mark.parametrize(("filetype", "extension", "builder"), FORMAT_ROWS)
def test_rejects_empty_input_without_leaking_details(
    filetype: str,
    extension: str,
    builder: Builder,
) -> None:
    _ = builder

    with pytest.raises(BackendError) as caught:
        process_document_sync(b"", f"sample{extension}")

    expected_empty: list[str] = []
    assert leaked_details(caught.value) == expected_empty, (
        f"the empty {filetype} error leaks details"
    )


@pytest.mark.parametrize(("filetype", "extension", "builder"), TOLERANT_ROWS)
def test_extracts_some_text_from_corrupt_tolerant_format(
    filetype: str,
    extension: str,
    builder: Builder,
) -> None:

    result = process_document_sync(
        corrupt_document(filetype, builder), f"broken{extension}"
    )

    outcome = (result["format"], bool(result["text"]))
    expected = (filetype, True)
    assert outcome == expected, f"the corrupt {filetype} input gave no text"


@pytest.mark.parametrize(("filetype", "extension", "builder"), STRICT_ROWS)
def test_rejects_corrupt_strict_format_without_leaking_details(
    filetype: str,
    extension: str,
    builder: Builder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepare_djvu(filetype, monkeypatch, return_code=1)
    corrupt = corrupt_document(filetype, builder)

    with pytest.raises(BackendError) as caught:
        process_document_sync(corrupt, f"corrupt{extension}")

    expected_empty: list[str] = []
    assert leaked_details(caught.value) == expected_empty, (
        f"the corrupt {filetype} error leaks parser details"
    )


@pytest.mark.parametrize(("filetype", "extension", "builder"), FORMAT_ROWS)
def test_keeps_cyrillic_and_emoji_text(
    filetype: str,
    extension: str,
    builder: Builder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepare_djvu(filetype, monkeypatch, UNICODE_TEXT.encode("utf-8"))

    result = process_document_sync(
        unicode_document(filetype, builder), f"юникод{extension}"
    )

    assert UNICODE_TEXT in result["text"], f"the {filetype} text lost Unicode"


@pytest.mark.parametrize(("filetype", "extension", "builder"), FORMAT_ROWS)
def test_truncates_registered_format_to_character_hint(
    filetype: str,
    extension: str,
    builder: Builder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepare_djvu(filetype, monkeypatch, b"Document text longer than the limit")
    limit = 5

    result = process_document_sync(
        builder(), f"limited{extension}", max_characters=limit
    )

    outcome = (result["characters"] <= limit, result["truncated"])
    expected = (True, True)
    assert outcome == expected, f"the {filetype} text ignored the character hint"


@pytest.mark.parametrize(
    ("builder", "filename", "expected_format", "expected_text"),
    OFFICE_CASES,
    ids=[row[2] for row in OFFICE_CASES],
)
def test_extracts_text_from_office_and_pdf_formats(
    builder: Builder,
    filename: str,
    expected_format: str,
    expected_text: str,
) -> None:
    result = process_document_sync(builder(), filename)

    outcome = (
        result["format"],
        expected_text in result["text"],
        result["characters"] == len(result["text"]),
    )
    expected = (expected_format, True, True)
    assert outcome == expected, f"the {expected_format} result is wrong"


def test_extracts_last_slide_of_a_long_presentation() -> None:
    slide_count = 60
    data = create_long_pptx(slide_count)

    result = process_document_sync(data, "godovoy-otchet.pptx")

    last_slide = "Slide 60"
    assert last_slide in result["text"], "a long presentation was not extracted"


def test_extracts_text_of_a_document_with_an_embedded_workbook() -> None:
    data = create_docx_with_embedded_workbook()

    result = process_document_sync(data, "prodazhi-s-diagrammoy.docx")

    body_text = "Document engine works!"
    assert body_text in result["text"], "a document with a chart was rejected"


def test_labels_presentation_slides() -> None:
    result = process_document_sync(create_pptx(), "deck.pptx")

    slide_header = "<!-- Слайд 1 -->"
    assert slide_header in result["text"], "the slide header is missing"


def test_ends_a_text_cut_inside_a_table_with_the_last_whole_row() -> None:
    limit = len("# DOCX test\n\nDocument engine works!\n\n| Name")

    result = process_document_sync(create_docx(), "kurzfassung.docx", limit)

    expected_text = "# DOCX test\n\nDocument engine works!"
    assert result["text"] == expected_text, "a part of a table row was returned"


def test_ends_a_csv_cut_by_the_text_limit_with_the_last_whole_row() -> None:
    data = b"Ort;Einwohner\nKiel;247000\n"
    limit = len("| Ort | Einwohner |\n| --- | --- |\n| Kiel")

    result = process_document_sync(data, "orte.csv", limit)

    outcome = (result["text"], result["truncated"])
    expected = ("| Ort | Einwohner |\n| --- | --- |", True)
    assert outcome == expected, "a CSV row was split"


@pytest.mark.parametrize(
    ("data", "name", "expected_format", "expected_text"),
    TEXT_CASES,
    ids=[row[2] for row in TEXT_CASES],
)
def test_extracts_text_from_text_formats(
    data: bytes,
    name: str,
    expected_format: str,
    expected_text: str,
) -> None:
    result = process_document_sync(data, name)

    outcome = (
        result["format"],
        expected_text in result["text"],
        result["characters"] == len(result["text"]),
    )
    expected = (expected_format, True, True)
    assert outcome == expected, f"the {expected_format} result is wrong"


def test_extracts_fb2_chapter_title_and_text() -> None:
    data = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b'    <FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0">\n'
        b"        <description><title-info><book-title>"
        b"Test Book</book-title></title-info></description>\n"
        b"        <body><section><p>FB2 Test Chapter</p>\n"
        b"        <p>Document engine works!</p></section></body>\n"
        b"    </FictionBook>"
    )

    result = process_document_sync(data, "test.fb2")

    chapter_title = "FB2 Test Chapter"
    chapter_text = "Document engine works!"
    outcome = (
        result["format"],
        chapter_title in result["text"],
        chapter_text in result["text"],
    )
    expected = ("fb2", True, True)
    assert outcome == expected, "the FB2 chapter title or text is missing"


def test_rejects_standalone_image() -> None:
    with pytest.raises(UnsupportedFormatError) as caught:
        process_document_sync(b"\x89PNG\r\n\x1a\n", "image.png")

    expected_message = "Формат не поддерживается Document Engine"
    assert caught.value.public_message == expected_message, "a PNG was accepted"


def test_dispatches_registered_extractor_and_builds_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pipeline_module, "detect_format", lambda _data, _name: "txt")
    monkeypatch.setitem(
        pipeline_module.REGISTRY,
        "txt",
        RecordingExtractor([], "extracted", "  extracted text  "),
    )

    result = pipeline_module.process_document_sync(b"payload", "note.txt")

    expected = {
        "format": "txt",
        "text": "extracted text",
        "characters": 14,
        "truncated": False,
    }
    assert result == expected, "the extractor text was not built into a result"


def test_validates_zip_before_calling_extractor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events = []
    monkeypatch.setattr(pipeline_module, "detect_format", lambda _data, _name: "docx")
    monkeypatch.setattr(
        pipeline_module,
        "validate_zip_archive",
        lambda _data: events.append("validated"),
    )
    monkeypatch.setitem(
        pipeline_module.REGISTRY,
        "docx",
        RecordingExtractor(events, "extracted", "word"),
    )

    result = pipeline_module.process_document_sync(b"zip payload", "note.docx")

    outcome = (events, result["format"], result["text"], result["truncated"])
    expected = (["validated", "extracted"], "docx", "word", False)
    assert outcome == expected, "the archive was not validated before extraction"


def test_runs_document_pipeline_steps_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    monkeypatch.setattr(
        pipeline_module,
        "detect_format",
        lambda _data, _name: events.append("detected format") or "odt",
    )
    monkeypatch.setattr(
        pipeline_module,
        "validate_zip_archive",
        lambda _data: events.append("validated zip"),
    )
    monkeypatch.setitem(
        pipeline_module.REGISTRY,
        "odt",
        RecordingExtractor(events, "extracted text", "Отчёт за Q3"),
    )
    payload = RecordingPayload(b"PK\x03\x04 office payload", events)

    pipeline_module.process_document_sync(payload, "quarterly.odt")

    expected = [
        "inspected input",
        "detected format",
        "validated zip",
        "extracted text",
    ]
    assert events == expected, "the document pipeline steps ran out of order"


def test_rejects_empty_document() -> None:
    with pytest.raises(DocumentRejectedError) as caught:
        process_document_sync(b"", "empty.txt")

    expected_message = "Документ пуст"
    assert caught.value.public_message == expected_message, "an empty file passed"


def test_rejects_undetected_format(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline_module, "detect_format", lambda _data, _name: None)

    with pytest.raises(UnsupportedFormatError) as caught:
        process_document_sync(b"image", "image.png")

    expected_code = "unsupported_format"
    assert caught.value.code == expected_code, "an undetected format was accepted"


def test_rejects_detected_format_without_extractor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pipeline_module, "detect_format", lambda _data, _name: "exe")

    with pytest.raises(UnsupportedFormatError) as caught:
        process_document_sync(b"MZ\x90\x00", "setup.exe")

    expected_code = "unsupported_format"
    assert caught.value.code == expected_code, "a format without extractor passed"


def test_rejects_document_one_byte_over_size_limit() -> None:
    oversized = b"q" * (50 * 1024 * 1024 + 1)

    with pytest.raises(PayloadTooLargeError) as caught:
        process_document_sync(oversized, "huge.txt")

    expected_status = 413
    assert caught.value.status_code == expected_status, "an oversized file passed"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (
            b"0123456789",
            {"format": "txt", "text": "01234", "characters": 5, "truncated": True},
        ),
        (
            b"12345",
            {"format": "txt", "text": "12345", "characters": 5, "truncated": False},
        ),
        (
            b"123456",
            {"format": "txt", "text": "12345", "characters": 5, "truncated": True},
        ),
    ],
    ids=["far_over_budget", "exact_budget", "one_over_budget"],
)
def test_applies_client_character_hint(
    data: bytes, expected: dict[str, object]
) -> None:
    result = process_document_sync(data, "note.txt", max_characters=5)

    assert result == expected, "the character hint was applied incorrectly"


@pytest.mark.parametrize(
    "hint",
    [0, -7, True, 2_000_001, 3.5, "12"],
    ids=["zero", "negative", "bool", "over_server_limit", "float", "string"],
)
def test_rejects_invalid_character_hint(hint: object) -> None:
    data = "Квитанция №17".encode()

    with pytest.raises(DocumentRejectedError) as caught:
        process_document_sync(data, "note.txt", max_characters=hint)

    expected_message = "Некорректный лимит длины текста"
    assert caught.value.public_message == expected_message, f"{hint!r} was accepted"


def test_hides_unexpected_extractor_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pipeline_module, "detect_format", lambda _data, _name: "txt")

    def fail_extractor(_data: object, _context: object) -> Never:
        error_message = "/private/path/to/parser-internal-error"
        raise RuntimeError(error_message)

    monkeypatch.setitem(pipeline_module.REGISTRY, "txt", fail_extractor)

    with pytest.raises(DocumentRejectedError) as caught:
        process_document_sync(b"payload", "note.txt")

    private_path = "/private/path"
    outcome = (caught.value.public_message, private_path in str(caught.value))
    expected_message = (
        "Не удалось прочитать документ: файл повреждён или имеет "
        "неподдерживаемую структуру"
    )
    expected = (expected_message, False)
    assert outcome == expected, "the extractor failure leaked its details"


def test_maps_deadline_expiration_to_safe_backend_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pipeline_module, "detect_format", lambda *_args: "txt")

    def check() -> Never:
        raise DeadlineExceededError

    expired_deadline = SimpleNamespace(check=check)

    with pytest.raises(ProcessingTimeoutError) as caught:
        process_document_sync(
            b"Draft_v2 (final)\r\n", "note.txt", deadline=expired_deadline
        )

    expected_code = "processing_timeout"
    assert caught.value.code == expected_code, "an expired deadline was not mapped"


@pytest.mark.parametrize(
    ("failure", "expected_code"),
    [
        (MemoryError, "payload_too_large"),
        (DeadlineExceededError, "processing_timeout"),
    ],
)
def test_maps_a_parser_resource_failure_to_its_error_code(
    monkeypatch: pytest.MonkeyPatch,
    failure: type[Exception],
    expected_code: str,
) -> None:
    monkeypatch.setattr(pipeline_module, "detect_format", lambda *_args: "txt")

    def fail(_data: object, _context: object) -> Never:
        raise failure

    monkeypatch.setitem(pipeline_module.REGISTRY, "txt", fail)

    with pytest.raises(BackendError) as caught:
        process_document_sync(b"Vedomost 2026-Q4\n", "vedomost.txt")

    assert caught.value.code == expected_code, f"{failure.__name__} was not mapped"


def test_rejects_zip_with_corrupt_mimetype_member_as_unsupported() -> None:
    data = relabeled_zip("mimetype", b"\xfd" * 23, zipfile.ZIP_DEFLATED)

    with pytest.raises(DocumentRejectedError) as caught:
        process_document_sync(data, "contract-2026.docx")

    expected_code = "unsupported_format"
    assert caught.value.code == expected_code, (
        "a corrupt mimetype member did not end in a client error"
    )


def _open_pdf(monkeypatch: pytest.MonkeyPatch, *pages: FakePage) -> None:
    monkeypatch.setattr(pipeline_module, "detect_format", lambda *_args: "pdf")
    document = FakeDocument(pages)
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)


def test_cuts_a_pdf_after_a_page_that_fills_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _open_pdf(monkeypatch, FakePage("Пролог\tI"), FakePage("Epilogue ii"))
    first = "<!-- Страница 1 -->\n\nПролог\tI"

    result = process_document_sync(b"%PDF-1.7", "akt.pdf", max_characters=len(first))

    outcome = (result["text"], result["truncated"])
    expected = (first, True)
    assert outcome == expected, "the page after a full limit was not reported cut"


def test_keeps_a_pdf_complete_when_its_last_page_fills_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _open_pdf(monkeypatch, FakePage("Kapitel ZWÖLF"))
    limit = len("<!-- Страница 1 -->\n\nKapitel ZWÖLF")

    result = process_document_sync(b"%PDF-1.7", "kapitel.pdf", max_characters=limit)

    assert result["truncated"] is False, "a complete PDF was reported cut"


def test_keeps_a_pdf_complete_when_only_blank_pages_follow_a_full_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _open_pdf(monkeypatch, FakePage("Акт 1, сцена"), FakePage(drawn=False))
    limit = len("<!-- Страница 1 -->\n\nАкт 1, сцена")

    result = process_document_sync(b"%PDF-1.7", "scena.pdf", max_characters=limit)

    assert result["truncated"] is False, "a blank page was reported as cut text"


def test_reads_one_page_after_a_page_that_fills_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _open_pdf(monkeypatch, FakePage("Finale №2"), FakePage(), FakePage())
    scans: list[bytes] = []
    monkeypatch.setattr(
        pdf_module,
        "extract_image_text",
        lambda image, **_kwargs: scans.append(image) or "Скан 9",
    )
    limit = len("<!-- Страница 1 -->\n\nFinale №2")

    process_document_sync(b"%PDF-1.7", "finale.pdf", max_characters=limit)

    expected_scans = 1
    assert len(scans) == expected_scans, "pages past a full limit were recognized"


def test_logs_the_text_limit_when_a_page_follows_a_full_limit(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _open_pdf(monkeypatch, FakePage("Глава 5"), FakePage("Глава 6"))
    caplog.set_level(logging.INFO, logger=pipeline_module.logger.name)
    limit = len("<!-- Страница 1 -->\n\nГлава 5")

    process_document_sync(b"%PDF-1.7", "glavy.pdf", max_characters=limit)

    messages = [record.getMessage() for record in caplog.records]
    expected = ["Document extracted: format=pdf stop_reason=text_limit"]
    assert messages == expected, "the stop of a full limit was not logged as text"


def test_cuts_a_djvu_after_a_page_that_fills_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepare_djvu_pages(monkeypatch, "Предисловие", "Оглавление")
    first = "<!-- Страница 1 -->\n\nПредисловие"

    result = process_document_sync(
        b"AT&TFORM djvu", "kniga.djvu", max_characters=len(first)
    )

    outcome = (result["text"], result["truncated"])
    expected = (first, True)
    assert outcome == expected, "the DJVU page after a full limit was not reported cut"


def test_keeps_a_djvu_complete_when_its_last_page_fills_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepare_djvu_pages(monkeypatch, "Anlage 7")
    limit = len("<!-- Страница 1 -->\n\nAnlage 7")

    result = process_document_sync(
        b"AT&TFORM djvu", "anlage.djvu", max_characters=limit
    )

    assert result["truncated"] is False, "a complete DJVU was reported cut"


def test_closes_the_document_when_the_deadline_expires_between_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = FakeDocument([FakePage(), FakePage()])
    monkeypatch.setattr(pipeline_module, "detect_format", lambda *_args: "pdf")
    monkeypatch.setattr(pdf_module.pymupdf, "open", lambda **_kwargs: document)
    expired: list[bool] = []
    monkeypatch.setattr(
        pdf_module,
        "extract_image_text",
        lambda _image, **_kwargs: expired.append(True) or "Скан 3",
    )

    def check() -> None:
        if expired:
            raise DeadlineExceededError

    with pytest.raises(ProcessingTimeoutError) as caught:
        process_document_sync(
            b"%PDF-1.7", "srok.pdf", deadline=SimpleNamespace(check=check)
        )

    outcome = (caught.value.code, document.closed)
    expected = ("processing_timeout", True)
    assert outcome == expected, "the document stayed open after the deadline"
