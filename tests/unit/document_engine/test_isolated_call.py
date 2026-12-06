# Copyright (c) 2026 Nikolai Zelensky

"""Tests for running a call in an isolated child process."""

from __future__ import annotations

import logging
import multiprocessing
import resource
import sys
from typing import TYPE_CHECKING

import pytest

from audiodoc.document_engine.isolated_call import (
    MAX_FORWARDED_RECORDS,
    IsolatedMemoryError,
    IsolatedTimeoutError,
    run_isolated,
)
from tests.support.document_engine import child_targets
from tests.support.document_engine.processes import wait_until_gone

if TYPE_CHECKING:
    from multiprocessing.context import ForkServerContext
    from pathlib import Path


@pytest.fixture(name="context")
def fixture_context() -> ForkServerContext:
    """Return the fork server context that starts the children."""
    return multiprocessing.get_context("forkserver")


def test_returns_the_result_of_the_call(context: ForkServerContext) -> None:
    text = "накладная № 48-Б"

    result = run_isolated(
        context, child_targets.shout, (text,), timeout=20, memory_limit=2**31
    )

    expected = "НАКЛАДНАЯ № 48-Б"
    assert result == expected, "the result of the child was not returned"


def test_reraises_the_error_of_the_call(context: ForkServerContext) -> None:
    message = "договор 7/2026 не найден"

    with pytest.raises(LookupError) as caught:
        run_isolated(
            context,
            child_targets.raise_lookup_error,
            (message,),
            timeout=20,
            memory_limit=2**31,
        )

    assert str(caught.value) == message, "the error of the child was not re-raised"


def test_reports_a_memory_error_of_the_call(context: ForkServerContext) -> None:
    with pytest.raises(IsolatedMemoryError) as caught:
        run_isolated(
            context,
            child_targets.raise_memory_error,
            (),
            timeout=20,
            memory_limit=2**31,
        )

    expected_message = "isolated call ran out of memory"
    assert str(caught.value) == expected_message, "a memory error was not reported"


def test_reports_a_child_that_exits_without_an_outcome(
    context: ForkServerContext,
) -> None:
    with pytest.raises(IsolatedMemoryError) as caught:
        run_isolated(
            context,
            child_targets.exit_without_outcome,
            (),
            timeout=20,
            memory_limit=2**31,
        )

    assert isinstance(caught.value.__cause__, EOFError), (
        "a child without an outcome was not reported as out of memory"
    )


def test_raises_a_timeout_for_a_call_that_hangs(
    context: ForkServerContext, tmp_path: Path
) -> None:
    pid_file = tmp_path / "pid файл.txt"

    with pytest.raises(IsolatedTimeoutError) as caught:
        run_isolated(
            context,
            child_targets.hang_after_writing_pid,
            (str(pid_file),),
            timeout=1.5,
            memory_limit=2**31,
        )

    expected_message = "isolated call timed out"
    assert str(caught.value) == expected_message, "a hung call did not time out"


def test_kills_the_child_of_a_call_that_hangs(
    context: ForkServerContext, tmp_path: Path
) -> None:
    pid_file = tmp_path / "zavis-31.pid"
    with pytest.raises(IsolatedTimeoutError):
        run_isolated(
            context,
            child_targets.hang_after_writing_pid,
            (str(pid_file),),
            timeout=1.5,
            memory_limit=2**31,
        )

    pid = int(pid_file.read_text(encoding="utf-8"))

    assert wait_until_gone(pid), "the hung child was not killed"


def test_kills_the_program_started_by_a_call_that_hangs(
    context: ForkServerContext, tmp_path: Path
) -> None:
    pid_file = tmp_path / "ocr программа.pid"
    with pytest.raises(IsolatedTimeoutError):
        run_isolated(
            context,
            child_targets.run_program_writing_pid,
            (str(pid_file),),
            timeout=2.5,
            memory_limit=2**31,
        )

    pid = int(pid_file.read_text(encoding="utf-8"))

    assert wait_until_gone(pid), "the program of the killed child was not killed"


def test_replaces_an_unpicklable_result_with_an_error(
    context: ForkServerContext,
) -> None:
    with pytest.raises(RuntimeError) as caught:
        run_isolated(
            context, child_targets.return_lock, (), timeout=20, memory_limit=2**31
        )

    expected_message = "the outcome of the isolated call cannot be pickled"
    assert str(caught.value) == expected_message, (
        "an unpicklable result was not replaced"
    )


def test_replaces_an_error_that_cannot_be_rebuilt(
    context: ForkServerContext,
) -> None:
    with pytest.raises(RuntimeError) as caught:
        run_isolated(
            context,
            child_targets.raise_fixed_message_error,
            (),
            timeout=20,
            memory_limit=2**31,
        )

    expected_message = "the outcome of the isolated call cannot be pickled"
    assert str(caught.value) == expected_message, (
        "an error that cannot be rebuilt was not replaced"
    )


def test_forwards_the_log_records_of_the_child(
    context: ForkServerContext, caplog: pytest.LogCaptureFixture
) -> None:
    logger_name = "audiodoc.tests.child_ledger"
    caplog.set_level(logging.WARNING)

    run_isolated(
        context,
        child_targets.log_warnings,
        (logger_name, 2),
        timeout=20,
        memory_limit=2**31,
    )

    messages = [
        (record.name, record.getMessage())
        for record in caplog.records
        if record.name == logger_name
    ]
    expected = [
        (logger_name, "Квитанция 0 обработана"),
        (logger_name, "Квитанция 1 обработана"),
    ]
    assert messages == expected, "the log records of the child were not forwarded"


def test_forwards_a_bounded_number_of_log_records(
    context: ForkServerContext, caplog: pytest.LogCaptureFixture
) -> None:
    logger_name = "audiodoc.tests.chatty_child"
    caplog.set_level(logging.WARNING)

    run_isolated(
        context,
        child_targets.log_warnings,
        (logger_name, MAX_FORWARDED_RECORDS + 37),
        timeout=20,
        memory_limit=2**31,
    )

    forwarded = sum(record.name == logger_name for record in caplog.records)
    assert forwarded == MAX_FORWARDED_RECORDS, "the forwarded records were not capped"


def test_caps_the_data_memory_of_the_child_on_linux(
    context: ForkServerContext,
) -> None:
    memory_limit = 3 * 2**30 + 4096
    linux_platform = "linux"

    limit = run_isolated(
        context,
        child_targets.data_memory_limit,
        (),
        timeout=20,
        memory_limit=memory_limit,
    )

    expected = (
        memory_limit
        if sys.platform == linux_platform
        else resource.getrlimit(resource.RLIMIT_DATA)[0]
    )
    assert limit == expected, "the data memory of the child was not capped"
