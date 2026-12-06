# Copyright (c) 2026 Nikolai Zelensky

"""Tests for common subprocess runner."""

from __future__ import annotations

import math
import sys
from typing import TYPE_CHECKING, NamedTuple

import pytest

from audiodoc.document_engine.subprocess_runner import (
    MAX_STDERR_PREVIEW,
    SubprocessOutputLimitError,
    SubprocessTimeoutError,
    run_limited,
)
from tests.support.document_engine.processes import wait_until_gone

if TYPE_CHECKING:
    from pathlib import Path


class TimedOutRun(NamedTuple):
    """The processes of one run that hit its timeout."""

    parent_pid: int
    child_pid: int


@pytest.fixture(name="timed_out_run")
def fixture_timed_out_run(
    tmp_path: Path,
) -> TimedOutRun:
    """Run a process that starts a child and hangs until the runner kills it."""
    pid_file = tmp_path / "pids файл.txt"
    script = (
        "import os, subprocess, sys, time\n"
        "from pathlib import Path\n"
        "child = subprocess.Popen("
        "[sys.executable, '-c', 'import time; time.sleep(30)'])\n"
        f"Path({str(pid_file)!r}).write_text(f'{{os.getpid()}} {{child.pid}}')\n"
        "time.sleep(30)\n"
    )
    with pytest.raises(SubprocessTimeoutError):
        run_limited([sys.executable, "-c", script], timeout=1, max_output=100)
    parent_pid, child_pid = (int(pid) for pid in pid_file.read_text().split())
    pid_file.unlink()
    return TimedOutRun(parent_pid, child_pid)


@pytest.mark.parametrize("which", ["parent_pid", "child_pid"])
def test_timeout_kills_and_reaps_the_whole_process_group(
    timed_out_run: TimedOutRun, which: str
) -> None:
    gone = wait_until_gone(getattr(timed_out_run, which))

    assert gone is True, "a process of the timed-out group is still alive"


def test_returns_exit_code_of_failing_program() -> None:
    code, _, _ = run_limited(
        [sys.executable, "-c", "raise SystemExit(37)"], timeout=5, max_output=10
    )

    expected_code = 37
    assert code == expected_code, "the child exit code is lost"


def test_returns_binary_stdout_unchanged() -> None:
    payload = b"\x00\xff\r\n\x1b[31m\xd0\x96"
    script = f"import sys; sys.stdout.buffer.write({payload!r})"

    _, stdout, _ = run_limited(
        [sys.executable, "-c", script], timeout=5, max_output=len(payload)
    )

    assert stdout == payload, "stdout bytes were altered"


def test_returns_stderr_preview() -> None:
    script = "import sys; sys.stderr.buffer.write('diag-диагностика'.encode())"

    _, _, stderr = run_limited([sys.executable, "-c", script], timeout=5)

    expected_stderr = "diag-диагностика".encode()
    assert stderr == expected_stderr, "stderr preview is wrong"


def test_cuts_stderr_preview_to_its_limit() -> None:
    script = "import sys; sys.stderr.write('E' * 100_003)"

    _, _, stderr = run_limited([sys.executable, "-c", script], timeout=5)

    assert len(stderr) == MAX_STDERR_PREVIEW, "stderr preview is not bounded"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("AUDIODOC_AUDIO_KEY", "aK3-voice_9q"),
        ("AUDIODOC_DOCUMENT_KEY", "dZ7.docs-Lw2"),
        ("HF_TOKEN", "hf_Pq81xVb"),
    ],
)
def test_hides_secret_variables_from_the_program(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    script = f"import os, sys; sys.stdout.write(os.environ.get({name!r}, '<absent>'))"

    _, stdout, _ = run_limited([sys.executable, "-c", script], timeout=5)

    expected_stdout = b"<absent>"
    assert stdout == expected_stdout, "the program inherited a secret variable"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LANG", "C.UTF-8"),
        ("LC_ALL", "ru_RU.UTF-8"),
        ("TESSDATA_PREFIX", "/opt/tess data/5"),
        ("OMP_THREAD_LIMIT", "3"),
    ],
)
def test_passes_locale_and_tesseract_variables_to_the_program(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    script = f"import os, sys; sys.stdout.write(os.environ.get({name!r}, '<absent>'))"

    _, stdout, _ = run_limited([sys.executable, "-c", script], timeout=5)

    assert stdout == value.encode(), "the program lost a variable it needs"


def test_keeps_stdout_while_discarding_long_stderr() -> None:
    script = (
        "import sys; sys.stderr.write('W' * 3_000_007); sys.stderr.flush(); "
        "sys.stdout.write('ocr-текст')"
    )

    _, stdout, _ = run_limited([sys.executable, "-c", script], timeout=10)

    assert stdout == "ocr-текст".encode(), "long stderr blocked the program"


def test_passes_shell_syntax_as_literal_argument(tmp_path: Path) -> None:
    marker = tmp_path / "pwned"
    hostile = f"$(touch {marker}); `touch {marker}` | touch {marker} && echo *"
    script = "import sys; sys.stdout.write(sys.argv[1])"

    _, stdout, _ = run_limited(
        [sys.executable, "-c", script, hostile], timeout=5, max_output=1000
    )

    assert stdout == hostile.encode(), "shell syntax was interpreted"


def test_does_not_inherit_stdin() -> None:
    script = "import sys; sys.stdout.write(repr(sys.stdin.read()))"

    _, stdout, _ = run_limited([sys.executable, "-c", script], timeout=5)

    expected_stdout = b"''"
    assert stdout == expected_stdout, "the child could read the parent's stdin"


@pytest.mark.parametrize(("size", "limit"), [(5, 4), (1, 0), (70_000, 65_535)])
def test_rejects_stdout_over_limit(size: int, limit: int) -> None:
    script = f"import sys; sys.stdout.buffer.write(b'x' * {size})"

    with pytest.raises(SubprocessOutputLimitError) as caught:
        run_limited([sys.executable, "-c", script], timeout=5, max_output=limit)

    expected_message = "subprocess stdout exceeded its limit"
    assert str(caught.value) == expected_message, "oversized stdout was accepted"


def test_keeps_stdout_up_to_the_limit_in_the_error() -> None:
    script = "import sys; sys.stdout.buffer.write(b'Qz7-' * 9)"

    with pytest.raises(SubprocessOutputLimitError) as caught:
        run_limited([sys.executable, "-c", script], timeout=5, max_output=10)

    expected_output = b"Qz7-Qz7-Qz"
    assert caught.value.output == expected_output, "the stdout before the cap was lost"


def test_kills_a_program_that_outlives_its_timeout() -> None:
    with pytest.raises(SubprocessTimeoutError) as caught:
        run_limited(
            [sys.executable, "-c", "import time; time.sleep(20)"],
            timeout=0.05,
            max_output=100,
        )

    expected_message = "subprocess timed out"
    assert str(caught.value) == expected_message, "a hung program was not stopped"


def test_raises_for_missing_executable(tmp_path: Path) -> None:
    missing = tmp_path / "no-such-tool; rm -rf ~"

    with pytest.raises(FileNotFoundError) as caught:
        run_limited([str(missing)], timeout=5)

    assert caught.value.filename == str(missing), "the error names the wrong path"


@pytest.mark.parametrize("args", [[], [sys.executable, b"-c"], [sys.executable, None]])
def test_rejects_invalid_argument_vector(args: list[str]) -> None:
    with pytest.raises(ValueError, match="args") as caught:
        run_limited(args, timeout=1)

    expected_message = "args must be a non-empty list of strings"
    assert str(caught.value) == expected_message, "invalid argv was accepted"


@pytest.mark.parametrize("timeout", [0, -1, math.inf, math.nan, -math.inf])
def test_rejects_invalid_timeout(timeout: float) -> None:
    with pytest.raises(ValueError, match="timeout") as caught:
        run_limited([sys.executable, "-c", "pass"], timeout=timeout)

    expected_message = "timeout must be a finite positive number"
    assert str(caught.value) == expected_message, "invalid timeout was accepted"


@pytest.mark.parametrize("max_output", [-1, True, 2.5, "100", None])
def test_rejects_invalid_output_limit(max_output: int) -> None:
    with pytest.raises(ValueError, match="max_output") as caught:
        run_limited([sys.executable, "-c", "pass"], timeout=1, max_output=max_output)

    expected_message = "max_output must be a non-negative integer"
    assert str(caught.value) == expected_message, "invalid output limit accepted"
