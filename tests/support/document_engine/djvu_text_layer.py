# Copyright (c) 2026 Nikolai Zelensky
"""Deterministic DjVuLibre discovery and text layer output for pipeline tests."""

import pytest

import audiodoc.document_engine.extractors.djvu as djvu_module
import audiodoc.document_engine.extractors.djvu.text_layer as text_layer_module
from audiodoc.document_engine.extractors.djvu.tools import DjvuTools
from tests.support.document_engine.corrupt_documents import PRIVATE_DETAIL


def _mock_djvu(
    monkeypatch: pytest.MonkeyPatch, layer: bytes, *, return_code: int = 0
) -> None:
    """Replace DjVuLibre discovery and execution with deterministic responses."""
    tools = DjvuTools("djvused", "ddjvu")
    monkeypatch.setattr(djvu_module, "find_djvu_tools", lambda: tools)
    monkeypatch.setattr(
        text_layer_module,
        "run_limited",
        lambda *_args, **_kwargs: (return_code, layer, PRIVATE_DETAIL.encode()),
    )


def prepare_djvu(
    filetype: str,
    monkeypatch: pytest.MonkeyPatch,
    output: bytes = b"DJVU text layer works!",
    *,
    return_code: int = 0,
) -> None:
    """Replace DjVuLibre only when the row under test is the DjVu format."""
    djvu_type = "djvu"
    if filetype == djvu_type:
        _mock_djvu(monkeypatch, b"1\n" + output + b"\f", return_code=return_code)


def prepare_djvu_pages(monkeypatch: pytest.MonkeyPatch, *pages: str) -> None:
    """Replace DjVuLibre with tools whose text layer holds the given pages."""
    layer = f"{len(pages)}\n" + "".join(f"{page}\f" for page in pages)
    _mock_djvu(monkeypatch, layer.encode())
