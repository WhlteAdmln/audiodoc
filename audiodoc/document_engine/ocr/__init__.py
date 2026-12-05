# Copyright (c) 2026 Nikolai Zelensky
"""OCR helpers built on Pillow and Tesseract."""

import io
import logging

from PIL import Image, UnidentifiedImageError
from PIL.Image import DecompressionBombError

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.errors.images import (
    EmptyImageError,
    ImageTooLargeError,
    UnknownImageFormatError,
    UnsupportedOcrImageFormatError,
)
from audiodoc.document_engine.ocr.preprocessing import SUPPORTED_IMAGE_FORMATS
from audiodoc.document_engine.ocr.recognize import recognize_pages
from audiodoc.document_engine.ocr.tesseract import DEFAULT_OCR_LANGUAGES, ensure_ready

logger = logging.getLogger(__name__)


def extract_image_text(
    data: bytes,
    languages: str = DEFAULT_OCR_LANGUAGES,
    *,
    deadline: Deadline | None = None,
) -> str:
    """Recognize text from an image after cached dependency and format checks."""
    if deadline is not None:
        deadline.check()
    if not data:
        raise EmptyImageError

    ensure_ready(languages)
    try:
        image = Image.open(io.BytesIO(data))
    except UnidentifiedImageError as error:
        raise UnknownImageFormatError from error
    except DecompressionBombError as error:
        raise ImageTooLargeError from error

    with image:
        if image.format not in SUPPORTED_IMAGE_FORMATS:
            raise UnsupportedOcrImageFormatError
        return recognize_pages(image, languages, deadline=deadline)


__all__ = ["DEFAULT_OCR_LANGUAGES", "extract_image_text"]
