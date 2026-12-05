# Copyright (c) 2026 Nikolai Zelensky
"""Module-level calls that tests run in a child process.

The child process imports this module to find its target, so it stays light and
free of import side effects.
"""

import logging
import os
import resource
import sys
import threading
from pathlib import Path
from typing import NoReturn

from audiodoc.document_engine.subprocess_runner import run_limited

PROGRAM_SECONDS = 120.0


def shout(text: str) -> str:
    """Return the text in upper case."""
    return text.upper()


def raise_lookup_error(message: str) -> NoReturn:
    """Raise a lookup error with the message."""
    raise LookupError(message)


class FixedMessageError(Exception):
    """An error whose constructor takes no arguments, so unpickling fails."""

    def __init__(self) -> None:
        """Initialize the error with a fixed message."""
        super().__init__("Сбой разбора, код 0x1F")


def raise_fixed_message_error() -> NoReturn:
    """Raise an error that cannot be rebuilt from its args."""
    raise FixedMessageError


def raise_memory_error() -> NoReturn:
    """Raise the error of a failed allocation."""
    raise MemoryError


def exit_without_outcome() -> NoReturn:
    """End the process at once, as the kernel does after a fatal signal."""
    os._exit(3)


def hang_after_writing_pid(path: str) -> None:
    """Write the process identifier to the file and wait forever."""
    Path(path).write_text(str(os.getpid()), encoding="utf-8")
    threading.Event().wait()


def run_program_writing_pid(path: str) -> None:
    """Run a program that writes its process identifier to the file and waits."""
    script = (
        "import os, pathlib, sys, time; "
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid()), encoding='utf-8'); "
        "time.sleep(float(sys.argv[2]))"
    )
    run_limited(
        [sys.executable, "-c", script, path, str(PROGRAM_SECONDS)],
        timeout=PROGRAM_SECONDS,
    )


def log_warnings(logger_name: str, count: int) -> None:
    """Log the given number of numbered warnings."""
    logger = logging.getLogger(logger_name)
    for number in range(count):
        logger.warning("Квитанция %s обработана", number)


def return_lock() -> object:
    """Return an object that cannot be pickled."""
    return threading.Lock()


def data_memory_limit() -> int:
    """Return the soft limit of the data memory of this process."""
    return resource.getrlimit(resource.RLIMIT_DATA)[0]
