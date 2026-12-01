# Copyright (c) 2026 Nikolai Zelensky
"""Run a call in a child process with a memory cap and kill it at its deadline.

A thread cannot be stopped from outside, so a library call that never returns
would hold its work slot until it ends. The child process runs the call under a
cap on its data memory and is killed when the time runs out. The log records of
the child travel back with the outcome and pass through the parent's handlers.
"""

from __future__ import annotations

import copy
import logging
import pickle
import queue
import resource
from contextlib import suppress
from logging.handlers import QueueHandler
from typing import TYPE_CHECKING, NamedTuple, TypeVar, cast

import psutil

if TYPE_CHECKING:
    from collections.abc import Callable
    from multiprocessing.connection import Connection
    from multiprocessing.context import ForkServerContext
    from multiprocessing.process import BaseProcess

_Result = TypeVar("_Result")

logger = logging.getLogger(__name__)

MAX_FORWARDED_RECORDS = 200
EXIT_GRACE_SECONDS = 5.0


class IsolatedTimeoutError(TimeoutError):
    """The child process did not finish before its deadline and was killed."""

    def __init__(self, message: str = "isolated call timed out") -> None:
        """Initialize the timeout error with its default message."""
        super().__init__(message)


class IsolatedMemoryError(MemoryError):
    """The child process ran out of memory or exited without an outcome."""

    def __init__(self, message: str = "isolated call ran out of memory") -> None:
        """Initialize the memory error with its default message."""
        super().__init__(message)


class _UnpicklableOutcomeError(RuntimeError):
    """Raised when the child cannot send the outcome of its call."""

    def __init__(
        self, message: str = "the outcome of the isolated call cannot be pickled"
    ) -> None:
        """Initialize the error with its default message."""
        super().__init__(message)


class _Outcome(NamedTuple):
    """What the child sends back: its log records and a result or an error."""

    records: list[logging.LogRecord]
    value: object
    failed: bool


class _RecordBuffer(QueueHandler):
    """Collect a bounded number of prepared, picklable log records."""

    def __init__(self) -> None:
        """Start with no records."""
        super().__init__(queue.SimpleQueue())
        self.records: list[logging.LogRecord] = []

    def enqueue(self, record: logging.LogRecord) -> None:
        """Keep the record unless the buffer is full."""
        if len(self.records) < MAX_FORWARDED_RECORDS:
            self.records.append(record)


def _limit_memory(limit: int) -> None:
    """Cap the data memory of the current process.

    Linux enforces ``RLIMIT_DATA``; macOS rejects any value below its current
    limit. A rejected value leaves the current limit, which is then stricter or
    not enforced by the platform.
    """
    with suppress(ValueError, OSError):
        resource.setrlimit(resource.RLIMIT_DATA, (limit, limit))


def _run_target(
    target: Callable[..., object], args: tuple[object, ...]
) -> tuple[object, bool]:
    """Call the target and return its result or its error."""
    try:
        return target(*args), False
    except MemoryError:
        return IsolatedMemoryError(), True
    except Exception as error:
        logger.debug("Isolated call failed; the parent re-raises it", exc_info=True)
        return _portable(error), True


def _portable(error: Exception) -> Exception:
    """Return the error, or a stand-in when it cannot be rebuilt from its args.

    Unpickling calls the error class with its args, as copying does; an error
    whose constructor takes other arguments cannot reach the parent.
    """
    try:
        copy.copy(error)
    except TypeError:
        return _UnpicklableOutcomeError()
    return error


def _serve(
    sender: Connection[_Outcome, object],
    target: Callable[..., object],
    args: tuple[object, ...],
    memory_limit: int,
    log_level: int,
) -> None:
    """Run the target in the child process and send its outcome back."""
    buffer = _RecordBuffer()
    root = logging.getLogger()
    root.handlers = [buffer]
    root.setLevel(log_level)
    _limit_memory(memory_limit)

    value, failed = _run_target(target, args)
    with sender:
        try:
            sender.send(_Outcome(buffer.records, value, failed))
        except (pickle.PicklingError, TypeError, AttributeError):
            sender.send(_Outcome([], _UnpicklableOutcomeError(), failed=True))


def _kill_descendants(pid: int) -> None:
    """Freeze the child, then kill every process it has started.

    External programs run in their own process groups, so killing the child
    alone would leave them running. The stopped child cannot start another one
    while its descendants are collected.
    """
    with suppress(psutil.NoSuchProcess):
        child = psutil.Process(pid)
        child.suspend()
        for descendant in child.children(recursive=True):
            with suppress(psutil.NoSuchProcess):
                descendant.kill()


def _receive(
    process: BaseProcess, receiver: Connection[object, _Outcome], timeout: float
) -> _Outcome:
    """Wait for the outcome of the child until the timeout, then for its exit."""
    if not receiver.poll(timeout):
        raise IsolatedTimeoutError
    try:
        outcome = receiver.recv()
    except EOFError as error:
        raise IsolatedMemoryError from error
    process.join(EXIT_GRACE_SECONDS)
    return outcome


def run_isolated(
    context: ForkServerContext,
    target: Callable[..., _Result],
    args: tuple[object, ...],
    *,
    timeout: float,
    memory_limit: int,
) -> _Result:
    """Run ``target(*args)`` in a child process and return its result.

    Args:
        context: Fork server context that starts the child process.
        target: Picklable module-level function to call in the child.
        args: Picklable arguments of the call.
        timeout: Seconds to wait for the outcome before the child is killed.
        memory_limit: Cap on the data memory of the child in bytes.

    Returns:
        The result of the call.

    Raises:
        IsolatedTimeoutError: If the call does not finish within ``timeout``.
        IsolatedMemoryError: If the child runs out of memory or exits without an
            outcome.

    """
    log_level = logging.getLogger().getEffectiveLevel()
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=_serve,
        args=(sender, target, args, memory_limit, log_level),
        daemon=True,
    )
    with receiver:
        with sender:
            process.start()
        try:
            outcome = _receive(process, receiver, timeout)
        finally:
            if process.pid is not None:
                _kill_descendants(process.pid)
            process.kill()
            process.join()
            process.close()

    for record in outcome.records:
        logging.getLogger(record.name).handle(record)
    if outcome.failed:
        raise cast("BaseException", outcome.value)
    return cast("_Result", outcome.value)
