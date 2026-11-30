# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the asynchronous Document Engine runner."""

import asyncio
from typing import Never

import pytest

from audiodoc.common.isolated_call import IsolatedMemoryError
from audiodoc.common.work_queue import WorkQueue
from audiodoc.document_engine import runner
from audiodoc.errors.documents import PayloadTooLargeError, ProcessingTimeoutError


def test_extracts_a_document_in_a_child_process() -> None:
    data = "Акт сверки №12\r\nИтого: 4 500 ₽\r\n".encode()

    result = asyncio.run(
        runner.process_document(
            data, "akt-sverki.txt", queue=WorkQueue(workers=1, max_waiting=4)
        )
    )

    expected = {
        "format": "txt",
        "text": "Акт сверки №12\r\nИтого: 4 500 ₽",
        "characters": 30,
        "truncated": False,
    }
    assert result == expected, "the child process did not extract the document"


def test_reports_an_expired_deadline_as_a_processing_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner, "DOCUMENT_PROCESSING_TIMEOUT", 1e-9)
    data = b"Opis 3; strok: 2\n"

    with pytest.raises(ProcessingTimeoutError) as caught:
        asyncio.run(
            runner.process_document(
                data, "opis.txt", queue=WorkQueue(workers=1, max_waiting=1)
            )
        )

    expected_code = "processing_timeout"
    assert caught.value.code == expected_code, "an expired deadline was not mapped"


def test_reports_a_child_out_of_memory_as_a_payload_too_large(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def run_out_of_memory(*_args: object, **_kwargs: object) -> Never:
        raise IsolatedMemoryError

    monkeypatch.setattr(runner, "run_isolated", run_out_of_memory)
    data = b"<table><tr><td>Q3</td></tr></table>"

    with pytest.raises(PayloadTooLargeError) as caught:
        asyncio.run(
            runner.process_document(
                data, "otchet.html", queue=WorkQueue(workers=2, max_waiting=0)
            )
        )

    expected_code = "payload_too_large"
    assert caught.value.code == expected_code, "a child out of memory was not mapped"
