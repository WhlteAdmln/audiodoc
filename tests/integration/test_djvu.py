# Copyright (c) 2026 Nikolai Zelensky
"""Integration tests for DjVu processing with OCR."""

import importlib
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from PIL import Image

from audiodoc.document_engine.pipeline import process_document_sync
from tests.support.document_engine.builders import create_ocr_image

if TYPE_CHECKING:
    from tests.support.document_engine.tesseract import PytesseractModule

pytestmark = pytest.mark.integration


def _tools(*names: str) -> dict[str, str]:
    tool_paths: dict[str, str] = {}
    for name in names:
        executable = shutil.which(name)
        if executable is not None:
            tool_paths[name] = executable
    missing = [name for name in names if name not in tool_paths]
    if missing:
        pytest.skip("Missing DJVU/OCR tools: " + ", ".join(missing))
    try:
        pytesseract = cast(
            "PytesseractModule",
            importlib.import_module("pytesseract"),
        )
    except ImportError as error:
        pytest.skip(f"Tesseract languages are unavailable: {error}")
    try:
        languages = set(pytesseract.get_languages(config=""))
    except (OSError, pytesseract.TesseractError) as error:
        pytest.skip(f"Tesseract languages are unavailable: {error}")
    if not {"rus", "eng"}.issubset(languages):
        pytest.skip("Tesseract language packs rus and eng are required")
    return tool_paths


def _run(*args: str) -> None:
    subprocess.run(  # noqa: S603 - a resolved DjVuLibre tool runs with fixed arguments.
        list(args),
        check=True,
        capture_output=True,
        timeout=60,
    )


def _scanned_page(c44: str, image: Image.Image, target: Path) -> Path:
    ppm_path = target.with_suffix(".ppm")
    image.convert("RGB").save(ppm_path)
    _run(c44, str(ppm_path), str(target))
    return target


def test_scanned_djvu_is_processed_with_ocr(tmp_path: Path) -> None:
    tool_paths = _tools("c44", "djvused", "ddjvu", "tesseract")
    with Image.open(BytesIO(create_ocr_image())) as image:
        djvu_path = _scanned_page(tool_paths["c44"], image, tmp_path / "scanned.djvu")

    text = process_document_sync(djvu_path.read_bytes(), djvu_path.name)["text"]

    missing_words = [word for word in ("Document Engine", "Hello") if word not in text]
    expected_missing: list[str] = []
    assert missing_words == expected_missing, "OCR lost words of the scanned page"


def test_recognizes_a_scanned_page_after_a_text_page(tmp_path: Path) -> None:
    tool_paths = _tools("c44", "djvm", "djvused", "ddjvu", "tesseract")
    with Image.open(BytesIO(create_ocr_image())) as image:
        scanned = _scanned_page(tool_paths["c44"], image, tmp_path / "scanned.djvu")
        with Image.new("RGB", image.size, "white") as blank:
            text_page = _scanned_page(tool_paths["c44"], blank, tmp_path / "text.djvu")
    script = tmp_path / "text-layer.dsed"
    script.write_text(
        'select 1\nset-txt\n(page 0 0 10 10 "Глава первая")\n.\nsave\n',
        encoding="utf-8",
    )
    _run(tool_paths["djvused"], str(text_page), "-f", str(script))
    document = tmp_path / "mixed.djvu"
    _run(tool_paths["djvm"], "-c", str(document), str(text_page), str(scanned))

    text = process_document_sync(document.read_bytes(), document.name)["text"]

    parts = ("Глава первая", "Страница 2", "Hello")
    missing = [part for part in parts if part not in text]
    expected_missing: list[str] = []
    assert missing == expected_missing, "the scanned page after a text page was lost"
