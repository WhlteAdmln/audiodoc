# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the shared and cached native tool check."""

import asyncio

import pytest

from audiodoc.document_engine import native_tools as native_tools_module
from audiodoc.document_engine.errors.diagnostics import DiagnosticsTimeoutError
from audiodoc.document_engine.native_tools import NativeToolsProbe
from tests.support.core.clock import FakeMonotonicClock
from tests.support.document_engine.native_tools import FakeNativeToolsCheck


def _install_check(
    monkeypatch: pytest.MonkeyPatch,
    check: FakeNativeToolsCheck,
) -> None:
    monkeypatch.setattr(native_tools_module, "check_native_tools", check)


@pytest.mark.asyncio
async def test_returns_the_status_of_the_native_tool_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("deu", "ukr"))
    _install_check(monkeypatch, check)

    status = await NativeToolsProbe().status()

    assert status == check.status, "the probe changed the status of the check"


@pytest.mark.asyncio
async def test_reuses_the_result_within_the_cache_lifetime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("fra",))
    _install_check(monkeypatch, check)
    clock = FakeMonotonicClock()
    probe = NativeToolsProbe(cache_seconds=45.0, clock=clock.monotonic)

    await probe.status()
    clock.advance(44.5)
    await probe.status()

    expected_calls = 1
    assert check.calls == expected_calls, "a fresh result was checked again"


@pytest.mark.asyncio
async def test_runs_a_new_check_after_the_cache_lifetime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("spa", "ita"))
    _install_check(monkeypatch, check)
    clock = FakeMonotonicClock()
    probe = NativeToolsProbe(cache_seconds=12.0, clock=clock.monotonic)

    await probe.status()
    clock.advance(12.0)
    await probe.status()

    expected_calls = 2
    assert check.calls == expected_calls, "an expired result was not checked again"


@pytest.mark.asyncio
async def test_shares_a_running_check_between_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("pol",), held=True)
    _install_check(monkeypatch, check)
    probe = NativeToolsProbe()

    async def release() -> None:
        check.release.set()

    await asyncio.gather(probe.status(), probe.status(), probe.status(), release())

    expected_calls = 1
    assert check.calls == expected_calls, "concurrent requests started several checks"


@pytest.mark.asyncio
async def test_runs_the_check_in_its_own_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("chi_sim",))
    _install_check(monkeypatch, check)

    await NativeToolsProbe().status()

    expected_prefix = "audiodoc-native-tools"
    assert check.thread_names[0].startswith(expected_prefix), (
        "the check ran in a thread of the shared pool"
    )


@pytest.mark.asyncio
async def test_raises_a_diagnostics_timeout_when_the_check_is_late(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("jpn",), held=True)
    _install_check(monkeypatch, check)
    probe = NativeToolsProbe(timeout=0.02)

    with pytest.raises(DiagnosticsTimeoutError) as caught:
        await probe.status()
    check.release.set()

    assert caught.type is DiagnosticsTimeoutError, "a late check was not reported"


@pytest.mark.asyncio
async def test_reuses_a_late_check_for_the_next_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("kor", "fin"), held=True)
    _install_check(monkeypatch, check)
    probe = NativeToolsProbe(timeout=0.02)

    with pytest.raises(DiagnosticsTimeoutError):
        await probe.status()
    check.release.set()
    await probe.status()

    expected_calls = 1
    assert check.calls == expected_calls, "a late check was started again"
