# Copyright (c) 2026 Nikolai Zelensky
"""Unit tests for bounded DJVU text extraction and page rendering."""

from pathlib import Path

import pytest

from audiodoc.core.deadline import Deadline, DeadlineExceededError
from audiodoc.core.errors import AppError
from audiodoc.document_engine.errors.documents import ProcessingTimeoutError
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.extractors.djvu import extract_djvu
from audiodoc.document_engine.extractors.djvu import ocr_pages as ocr_pages_module
from audiodoc.document_engine.extractors.djvu import text_layer as text_layer_module
from audiodoc.document_engine.extractors.djvu.ocr_pages import recognize_page
from audiodoc.document_engine.limits import DJVU_RENDER_MAX_SIZE, MAX_DOCUMENT_PAGES
from audiodoc.document_engine.ocr.tesseract import ensure_ready
from audiodoc.document_engine.text_budget import StopReason, TextBudget
from tests.support.document_engine.djvulibre import FakeDjvuLibre, ToolBehavior
from tests.support.document_engine.tesseract import FakeTesseract

_DJVU = b"AT&TFORM\x00\x00\x00\x08DJVUINFO"


@pytest.fixture(name="djvulibre")
def fixture_djvulibre(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeDjvuLibre:
    """Put fake DjVuLibre tools alone on PATH."""
    fake = FakeDjvuLibre(tmp_path)
    monkeypatch.setenv("PATH", str(fake.bin_dir))
    return fake


@pytest.fixture(name="tesseract")
def fixture_tesseract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeTesseract:
    """Add a fake Tesseract to the same PATH directory and forget earlier checks."""
    fake = FakeTesseract(tmp_path)
    monkeypatch.setenv("PATH", str(fake.bin_dir))
    ensure_ready.cache_clear()
    return fake


@pytest.fixture(name="scanned")
def fixture_scanned(
    djvulibre: FakeDjvuLibre, tesseract: FakeTesseract
) -> FakeDjvuLibre:
    """Make the document a scan: two pages with empty text layers for OCR."""
    djvulibre.configure("djvused", ToolBehavior(stdout=_layer(" \n\t", "")))
    tesseract.configure(pages=[b" one ", b" two "])
    return djvulibre


def _layer(*pages: str) -> bytes:
    return (f"{len(pages)}\n" + "".join(f"{page}\f" for page in pages)).encode()


def _rejection(data: bytes = _DJVU) -> str:
    with pytest.raises(AppError) as caught:
        extract_djvu(data)
    return str(caught.value)


def _tool_calls(djvulibre: FakeDjvuLibre, tool: str) -> list[list[str]]:
    return djvulibre.arguments_of(tool)


def _with_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *tools: str
) -> FakeDjvuLibre:
    fake = FakeDjvuLibre(tmp_path, tools=tools)
    monkeypatch.setenv("PATH", str(fake.bin_dir))
    return fake


@pytest.mark.usefixtures("djvulibre")
def test_returns_the_text_layer() -> None:
    text = extract_djvu(_DJVU)

    expected_text = "--- Страница 1 ---\ntext layer"
    assert text == expected_text, "the text layer was not returned"


def test_runs_no_ocr_tool_when_a_text_layer_exists(djvulibre: FakeDjvuLibre) -> None:
    extract_djvu(_DJVU)

    tools = [call["tool"] for call in djvulibre.calls]
    expected_tools = ["djvused"]
    assert tools == expected_tools, "OCR tools ran despite a text layer"


def test_hands_the_document_to_the_tool_as_a_file(djvulibre: FakeDjvuLibre) -> None:
    extract_djvu(_DJVU)

    assert djvulibre.calls[0]["document_exists"] is True, "the document was missing"


def test_removes_the_working_directory_after_success(
    djvulibre: FakeDjvuLibre,
) -> None:
    extract_djvu(_DJVU)

    document = Path(_tool_calls(djvulibre, "djvused")[0][0])
    assert document.parent.exists() is False, "the working directory was left"


def test_removes_the_working_directory_after_a_failure(
    djvulibre: FakeDjvuLibre,
) -> None:
    djvulibre.configure("djvused", ToolBehavior(exit_code=1))
    _rejection()

    document = Path(_tool_calls(djvulibre, "djvused")[0][0])
    assert document.parent.exists() is False, "the working directory was left"


def test_reads_the_text_layer_without_djvutxt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with_tools(tmp_path, monkeypatch, "djvused", "ddjvu")
    fake.configure("djvused", ToolBehavior(stdout=_layer("Глава 9")))

    text = extract_djvu(_DJVU)

    expected_text = "--- Страница 1 ---\nГлава 9"
    assert text == expected_text, "the text layer needed djvutxt"


def test_requires_djvused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _with_tools(tmp_path, monkeypatch, "ddjvu")

    message = _rejection()

    expected = "На сервере не установлена нужная программа"
    assert message == expected, "a missing djvused was not reported"


def test_requires_ddjvu_only_for_an_empty_text_layer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _with_tools(tmp_path, monkeypatch, "djvused")
    fake.configure("djvused", ToolBehavior(stdout=_layer("\n")))

    message = _rejection()

    expected = "На сервере не установлена нужная программа"
    assert message == expected, "missing OCR tools were not reported"


def test_hides_djvused_errors_behind_a_safe_message(
    djvulibre: FakeDjvuLibre,
) -> None:
    djvulibre.configure(
        "djvused", ToolBehavior(exit_code=10, stderr="/srv/private/doc.djvu: bad")
    )

    message = _rejection()

    expected = "Не удалось прочитать DJVU"
    assert message == expected, "djvused details reached the client"


def test_reads_the_page_count_and_text_layer_in_one_call(
    djvulibre: FakeDjvuLibre,
) -> None:
    extract_djvu(_DJVU)

    options = [args[1:] for args in _tool_calls(djvulibre, "djvused")]
    expected_options = [["-e", "n; print-pure-txt"]]
    assert options == expected_options, "djvused was not asked for the whole layer"


def test_labels_each_page_of_the_text_layer(djvulibre: FakeDjvuLibre) -> None:
    djvulibre.configure("djvused", ToolBehavior(stdout=_layer(" Вступление\n", "Итог")))

    text = extract_djvu(_DJVU)

    expected_text = "--- Страница 1 ---\nВступление\n\n--- Страница 2 ---\nИтог"
    assert text == expected_text, "text layer pages lost their labels"


def test_rejects_a_text_layer_with_more_pages_than_counted(
    djvulibre: FakeDjvuLibre,
) -> None:
    djvulibre.configure("djvused", ToolBehavior(stdout=b"2\nalpha\fbeta\fgamma\f"))

    message = _rejection()

    expected = "Не удалось прочитать DJVU"
    assert message == expected, "a text layer that disagrees with the count passed"


def test_rejects_a_text_layer_with_fewer_pages_than_counted(
    djvulibre: FakeDjvuLibre,
) -> None:
    djvulibre.configure("djvused", ToolBehavior(stdout=b"3\nalpha\fbeta\f"))

    message = _rejection()

    expected = "Не удалось прочитать DJVU"
    assert message == expected, "a short text layer passed as complete"


def test_replaces_invalid_utf8_in_the_text_layer(djvulibre: FakeDjvuLibre) -> None:
    djvulibre.configure(
        "djvused", ToolBehavior(stdout=b"1\n\xff\xfe" + "текст\f".encode())
    )

    text = extract_djvu(_DJVU)

    expected_text = (
        "--- Страница 1 ---\n\N{REPLACEMENT CHARACTER}\N{REPLACEMENT CHARACTER}текст"
    )
    assert text == expected_text, "invalid bytes were not replaced"


def test_cuts_an_oversized_text_layer_at_the_byte_cap(
    djvulibre: FakeDjvuLibre, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(text_layer_module, "MAX_EXTRACTED_TEXT_LENGTH", 3)
    djvulibre.configure("djvused", ToolBehavior(stdout="1\nab\nвгде\f".encode()))

    text = extract_djvu(_DJVU)

    expected_text = "--- Страница 1 ---\nab\nвгд"
    assert text == expected_text, "the text layer was not cut at a whole character"


def test_marks_an_oversized_text_layer_truncated(
    djvulibre: FakeDjvuLibre, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(text_layer_module, "MAX_EXTRACTED_TEXT_LENGTH", 4)
    djvulibre.configure("djvused", ToolBehavior(stdout=b"1\nSeite 1 bis 40\f"))
    context = ExtractContext(TextBudget(9_001), Deadline(30))

    extract_djvu(_DJVU, context=context)

    assert context.budget.stop_reason is StopReason.TEXT_LIMIT, "the cut was missed"


def test_returns_the_pages_read_before_the_byte_cap(
    djvulibre: FakeDjvuLibre, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(text_layer_module, "MAX_EXTRACTED_TEXT_LENGTH", 4)
    djvulibre.configure(
        "djvused", ToolBehavior(stdout=b"3\nok\fpart two is long\fthree\f")
    )

    text = extract_djvu(_DJVU)

    expected_text = "--- Страница 1 ---\nok\n\n--- Страница 2 ---\npart two is"
    assert text == expected_text, "pages before the byte cap were lost"


@pytest.mark.usefixtures("tesseract")
def test_renders_no_page_beyond_the_byte_cap(
    djvulibre: FakeDjvuLibre, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(text_layer_module, "MAX_EXTRACTED_TEXT_LENGTH", 3)
    djvulibre.configure("djvused", ToolBehavior(stdout=b"4\nfirst page\f\f\f\f"))

    extract_djvu(_DJVU)

    expected_empty: list[list[str]] = []
    assert _tool_calls(djvulibre, "ddjvu") == expected_empty, "a cut page was rendered"


def test_rejects_a_text_layer_with_too_many_pages(djvulibre: FakeDjvuLibre) -> None:
    djvulibre.configure(
        "djvused", ToolBehavior(stdout=str(MAX_DOCUMENT_PAGES + 7).encode())
    )

    message = _rejection()

    expected = "В DJVU слишком много страниц"
    assert message == expected, "the page limit skipped the text layer"


def test_stops_a_hung_djvused(
    djvulibre: FakeDjvuLibre, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(text_layer_module, "SUBPROCESS_TIMEOUT", 0.3)
    djvulibre.configure("djvused", ToolBehavior(delay=10))

    message = _rejection()

    expected = "Превышено время извлечения текста DJVU"
    assert message == expected, "a hung djvused was not stopped"


def test_reports_the_shared_deadline_during_djvused(
    djvulibre: FakeDjvuLibre,
) -> None:
    djvulibre.configure("djvused", ToolBehavior(delay=10))

    with pytest.raises(DeadlineExceededError) as caught:
        extract_djvu(_DJVU, deadline=Deadline(0.3))

    expected_message = "processing deadline exceeded"
    assert str(caught.value) == expected_message, "the deadline was not reported"


@pytest.mark.usefixtures("scanned")
def test_recognizes_each_page_of_a_scan() -> None:
    text = extract_djvu(_DJVU)

    expected_text = "--- Страница 1 ---\none\n\n--- Страница 2 ---\ntwo"
    assert text == expected_text, "the pages were not recognized in order"


def test_recognizes_a_scanned_page_between_text_pages(
    djvulibre: FakeDjvuLibre, tesseract: FakeTesseract
) -> None:
    djvulibre.configure("djvused", ToolBehavior(stdout=_layer("Пролог", " ", "Эпилог")))
    tesseract.configure(pages=[b" scanned middle "])

    text = extract_djvu(_DJVU)

    expected_text = (
        "--- Страница 1 ---\nПролог\n\n--- Страница 2 ---\nscanned middle"
        "\n\n--- Страница 3 ---\nЭпилог"
    )
    assert text == expected_text, "the scanned page between text pages was lost"


@pytest.mark.usefixtures("tesseract")
def test_renders_only_pages_without_a_text_layer(djvulibre: FakeDjvuLibre) -> None:
    djvulibre.configure("djvused", ToolBehavior(stdout=_layer("один", "", "три", "")))

    extract_djvu(_DJVU)

    pages = [args[1] for args in _tool_calls(djvulibre, "ddjvu")]
    expected_pages = ["-page=2", "-page=4"]
    assert pages == expected_pages, "a page with a text layer was rendered"


def test_maps_a_page_recognition_timeout_to_a_processing_timeout(
    scanned: FakeDjvuLibre, tesseract: FakeTesseract, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("audiodoc.document_engine.ocr.recognize.OCR_PAGE_TIMEOUT", 0.3)
    scanned.configure("djvused", ToolBehavior(stdout=_layer("")))
    tesseract.configure(delay=10)

    with pytest.raises(ProcessingTimeoutError) as caught:
        extract_djvu(_DJVU)

    expected = "Превышено время распознавания страницы изображения"
    assert str(caught.value) == expected, "a hung OCR page did not time out"


def test_renders_each_page_at_a_bounded_size(scanned: FakeDjvuLibre) -> None:
    extract_djvu(_DJVU)

    options = [args[:3] for args in _tool_calls(scanned, "ddjvu")]
    size = f"-size={DJVU_RENDER_MAX_SIZE}x{DJVU_RENDER_MAX_SIZE}"
    expected_options = [
        ["-format=tiff", "-page=1", size],
        ["-format=tiff", "-page=2", size],
    ]
    assert options == expected_options, "pages were rendered without bounds"


@pytest.mark.parametrize(
    "output",
    [b"not-a-number", b"", b"\xff\xfe", b"1e3", b"2.5", b"0x10"],
    ids=repr,
)
def test_rejects_an_invalid_page_count(scanned: FakeDjvuLibre, output: bytes) -> None:
    scanned.configure("djvused", ToolBehavior(stdout=output))

    message = _rejection()

    expected = "Некорректное количество страниц DJVU"
    assert message == expected, "an invalid page count was accepted"


@pytest.mark.parametrize("output", [b"0", b"-3", b"  0\n"], ids=repr)
def test_rejects_a_document_without_pages(
    scanned: FakeDjvuLibre, output: bytes
) -> None:
    scanned.configure("djvused", ToolBehavior(stdout=output))

    message = _rejection()

    expected = "В DJVU не найдено страниц"
    assert message == expected, "a document without pages was accepted"


@pytest.mark.parametrize(
    "output",
    [str(MAX_DOCUMENT_PAGES + 1).encode(), b"99999999999999999999"],
    ids=repr,
)
def test_rejects_too_many_pages(scanned: FakeDjvuLibre, output: bytes) -> None:
    scanned.configure("djvused", ToolBehavior(stdout=output))

    message = _rejection()

    expected = "В DJVU слишком много страниц"
    assert message == expected, "the page limit was not applied"


def test_renders_nothing_for_too_many_pages(scanned: FakeDjvuLibre) -> None:
    scanned.configure(
        "djvused", ToolBehavior(stdout=str(MAX_DOCUMENT_PAGES + 1).encode())
    )
    _rejection()

    expected_empty: list[list[str]] = []
    assert _tool_calls(scanned, "ddjvu") == expected_empty, "a page was rendered"


def test_rejects_an_oversized_render_output(scanned: FakeDjvuLibre) -> None:
    scanned.configure("ddjvu", ToolBehavior(stdout=b"warn " * 1000))

    message = _rejection()

    expected = "Результат программы DjVuLibre слишком большой"
    assert message == expected, "oversized ddjvu output was read"


@pytest.mark.usefixtures("scanned")
def test_skips_a_scanned_page_without_recognized_text(tesseract: FakeTesseract) -> None:
    tesseract.configure(pages=[b" \n", b"Seite zwei"])

    text = extract_djvu(_DJVU)

    expected_text = "--- Страница 2 ---\nSeite zwei"
    assert text == expected_text, "an empty scanned page left a label"


def test_rejects_a_failed_render(scanned: FakeDjvuLibre) -> None:
    scanned.configure(
        "ddjvu", ToolBehavior(exit_code=1, stderr="ddjvu: cannot decode page")
    )

    message = _rejection()

    expected = "Не удалось отобразить страницу DJVU"
    assert message == expected, "a failed render was accepted"


def test_rejects_a_render_that_writes_no_image(scanned: FakeDjvuLibre) -> None:
    scanned.configure("ddjvu", ToolBehavior())

    message = _rejection()

    expected = "Не удалось отобразить страницу DJVU"
    assert message == expected, "a missing rendered page was accepted"


def test_rejects_an_oversized_rendered_page(
    scanned: FakeDjvuLibre, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ocr_pages_module, "MAX_DJVU_PAGE_BYTES", 3)
    scanned.configure("ddjvu", ToolBehavior(page=b"four"))

    message = _rejection()

    expected = "Страница DJVU слишком велика для OCR"
    assert message == expected, "an oversized rendered page was accepted"


@pytest.mark.usefixtures("scanned")
def test_does_not_recognize_an_oversized_rendered_page(
    tesseract: FakeTesseract, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ocr_pages_module, "MAX_DJVU_PAGE_BYTES", 3)
    _rejection()

    expected_empty: list[list[str]] = []
    assert tesseract.recognitions == expected_empty, "an oversized page reached OCR"


def test_stops_a_hung_render(
    scanned: FakeDjvuLibre, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ocr_pages_module, "SUBPROCESS_TIMEOUT", 0.3)
    scanned.configure("ddjvu", ToolBehavior(delay=10))

    message = _rejection()

    expected = "Превышено время обработки DJVU"
    assert message == expected, "a hung ddjvu was not stopped"


def _ocr_into(pages: Path, scanned: FakeDjvuLibre) -> str:
    document = pages.parent / "scan.djvu"
    document.write_bytes(_DJVU)
    return recognize_page(document, pages, str(scanned.bin_dir / "ddjvu"), 2)


def test_removes_rendered_pages_after_recognition(
    scanned: FakeDjvuLibre, tmp_path: Path
) -> None:
    pages = tmp_path / "pages"
    pages.mkdir()
    _ocr_into(pages, scanned)

    expected_empty: list[str] = []
    leftovers = [path.name for path in pages.iterdir()]
    assert leftovers == expected_empty, "a rendered page was left on disk"


def test_removes_a_rendered_page_when_recognition_fails(
    scanned: FakeDjvuLibre, tesseract: FakeTesseract, tmp_path: Path
) -> None:
    tesseract.configure(exit_code=1)
    pages = tmp_path / "pages"
    pages.mkdir()
    with pytest.raises(AppError):
        _ocr_into(pages, scanned)

    expected_empty: list[str] = []
    leftovers = [path.name for path in pages.iterdir()]
    assert leftovers == expected_empty, "a failed page was left on disk"


def _exact_fit_context(
    scanned: FakeDjvuLibre, tesseract: FakeTesseract, pages: int
) -> ExtractContext:
    scanned.configure("djvused", ToolBehavior(stdout=_layer(*[""] * pages)))
    page_text = "Скан №5"
    tesseract.configure(pages=[page_text.encode()])
    budget = TextBudget(len(f"--- Страница 1 ---\n{page_text}"))
    return ExtractContext(budget=budget, deadline=Deadline(30))


def test_stops_at_an_exact_fit_when_more_pages_follow(
    scanned: FakeDjvuLibre, tesseract: FakeTesseract
) -> None:
    context = _exact_fit_context(scanned, tesseract, 2)

    text = extract_djvu(_DJVU, context=context)

    expected_text = "--- Страница 1 ---\nСкан №5"
    assert text == expected_text, "text beyond the budget was returned"


def test_marks_truncation_when_pages_remain_after_an_exact_fit(
    scanned: FakeDjvuLibre, tesseract: FakeTesseract
) -> None:
    context = _exact_fit_context(scanned, tesseract, 2)

    extract_djvu(_DJVU, context=context)

    assert context.budget.truncated is True, "the omitted page was not reported"


def test_records_page_limit_when_pages_remain_after_an_exact_fit(
    scanned: FakeDjvuLibre, tesseract: FakeTesseract
) -> None:
    context = _exact_fit_context(scanned, tesseract, 3)

    extract_djvu(_DJVU, context=context)

    assert context.budget.stop_reason is StopReason.PAGE_LIMIT, "page limit missed"


def test_renders_no_page_after_an_exact_fit(
    scanned: FakeDjvuLibre, tesseract: FakeTesseract
) -> None:
    context = _exact_fit_context(scanned, tesseract, 2)

    extract_djvu(_DJVU, context=context)

    expected_renders = 1
    assert len(_tool_calls(scanned, "ddjvu")) == expected_renders, "probed a page"


def test_exact_fit_on_the_last_page_is_not_truncated(
    scanned: FakeDjvuLibre, tesseract: FakeTesseract
) -> None:
    context = _exact_fit_context(scanned, tesseract, 1)

    extract_djvu(_DJVU, context=context)

    assert context.budget.truncated is False, "a complete document was truncated"
