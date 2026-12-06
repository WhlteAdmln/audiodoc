# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the document engine."""

import asyncio

import pytest

from audiodoc.document_engine import native_tools as native_tools_module
from audiodoc.document_engine.config import DocumentConfig
from audiodoc.document_engine.engine import DocumentEngine
from audiodoc.document_engine.limits import MAX_CONCURRENT_DOCUMENTS
from tests.support.core.work_queues import QueueCapacity, measure_capacity
from tests.support.document_engine.native_tools import FakeNativeToolsCheck


def test_sizes_the_work_queue_from_the_config() -> None:
    engine = DocumentEngine(DocumentConfig(max_waiting=3, key="doc-key-81"))
    actual = measure_capacity(engine.queue)
    expected = QueueCapacity(active=MAX_CONCURRENT_DOCUMENTS, waiting=3)
    assert actual == expected, "the work queue ignored the config"


def test_bounds_the_uploads_by_the_work_queue_size() -> None:
    engine = DocumentEngine(DocumentConfig(max_waiting=6, key=""))
    actual = measure_capacity(engine.uploads)
    expected = QueueCapacity(active=MAX_CONCURRENT_DOCUMENTS + 6, waiting=0)
    assert actual == expected, "the uploads are not bounded by the work queue"


def test_rejects_work_after_shutdown() -> None:
    engine = DocumentEngine(DocumentConfig(max_waiting=2, key="paper-key"))
    asyncio.run(engine.shutdown())
    actual = measure_capacity(engine.queue)
    expected = QueueCapacity(active=0, waiting=0)
    assert actual == expected, "a stopped engine admitted work"


def test_admits_work_again_after_a_new_startup() -> None:
    engine = DocumentEngine(DocumentConfig(max_waiting=5, key=""))
    asyncio.run(engine.shutdown())
    asyncio.run(engine.startup())
    actual = measure_capacity(engine.queue)
    expected = QueueCapacity(active=MAX_CONCURRENT_DOCUMENTS, waiting=5)
    assert actual == expected, "a restarted engine rejected work"


def test_reports_the_native_tools_in_readiness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("ukr", "kat"))
    monkeypatch.setattr(native_tools_module, "check_native_tools", check)
    engine = DocumentEngine(DocumentConfig(max_waiting=1, key="ready-key-9"))
    actual = asyncio.run(engine.readiness())
    expected = {"tesseract": True, "languages": ["ukr", "kat"], "djvulibre": True}
    assert actual == expected, "readiness misreported the native tools"
