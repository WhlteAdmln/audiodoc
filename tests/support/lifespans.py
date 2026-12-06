# Copyright (c) 2026 Nikolai Zelensky
"""Lifespan runs of the application with fake startup collaborators."""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

import audiodoc.main as main_module
import audiodoc.transcription_engine.model as model_module
from audiodoc.config import Settings
from audiodoc.core.errors import ServerBusyError
from audiodoc.transcription_engine import engine as engine_module
from tests.support.transcription_engine.whisper import silent_model

if TYPE_CHECKING:
    from pathlib import Path

    from fastapi import FastAPI

    from audiodoc.core.work_queue import WorkQueue
    from audiodoc.transcription_engine.config import TranscriptionConfig
    from audiodoc.transcription_engine.model import ModelHolder


class _TempDirectoryPermissionError(PermissionError):
    """Raised when temporary storage cannot be prepared."""

    def __init__(self) -> None:
        """Initialize the temporary storage error."""
        super().__init__("Temporary directory is not writable")


async def _hold_queue_slot(
    queue: WorkQueue,
    started: asyncio.Event,
    release: asyncio.Event,
) -> None:
    async with queue.slot():
        started.set()
        await release.wait()


async def _enter_slot(queue: WorkQueue) -> None:
    async with queue.slot():
        pass


async def _rejects_work(queue: WorkQueue) -> bool:
    try:
        await _enter_slot(queue)
    except ServerBusyError:
        return True
    return False


async def _stop_while_jobs_run(
    queues: tuple[WorkQueue, WorkQueue],
    started: list[asyncio.Event],
    stop: asyncio.Event,
    lifespan_task: asyncio.Task[None],
) -> tuple[bool, list[bool]]:
    await asyncio.gather(*(event.wait() for event in started))
    stop.set()
    await asyncio.sleep(0)
    stopped_early = lifespan_task.done()
    rejected = await asyncio.gather(*(_rejects_work(queue) for queue in queues))
    return stopped_early, list(rejected)


async def observe_lifespan_shutdown(
    application: FastAPI,
) -> tuple[bool, list[bool]]:
    """Stop the lifespan while both queues run a job and report what shutdown did."""
    queues = (
        application.state.document_engine.queue,
        application.state.transcription_engine.queue,
    )
    started = [asyncio.Event(), asyncio.Event()]
    release_jobs = asyncio.Event()
    entered = asyncio.Event()
    stop = asyncio.Event()

    async def run_lifespan() -> None:
        async with main_module.lifespan(application):
            entered.set()
            await stop.wait()

    lifespan_task = asyncio.create_task(run_lifespan())
    await entered.wait()
    jobs = [
        asyncio.create_task(_hold_queue_slot(queue, event, release_jobs))
        for queue, event in zip(queues, started, strict=True)
    ]
    try:
        observed = await _stop_while_jobs_run(queues, started, stop, lifespan_task)
    finally:
        release_jobs.set()
        stop.set()
        await asyncio.gather(*jobs, lifespan_task)
    return observed


def patch_startup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Replace the startup collaborators with fakes that touch nothing."""
    monkeypatch.setattr(os, "umask", lambda _mask: 0o022)
    monkeypatch.setattr(
        main_module, "check_security_settings", lambda _configured: None
    )
    monkeypatch.setattr(engine_module, "ensure_temp_dir", lambda _configured: tmp_path)
    monkeypatch.setattr(engine_module, "cleanup_stale_files", lambda _configured: None)
    monkeypatch.setattr(model_module, "_build_model", lambda _config: silent_model())


def run_two_lifespans(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> dict[str, object]:
    """Run the lifespans of two applications and report their model holders."""
    first_settings = Settings(WHISPER_MODEL_SIZE="tiny")
    second_settings = Settings(WHISPER_MODEL_SIZE="base")
    received: list[TranscriptionConfig] = []

    def build_model(config: TranscriptionConfig) -> object:
        received.append(config)
        return silent_model()

    patch_startup(monkeypatch, tmp_path)
    monkeypatch.setattr(model_module, "_build_model", build_model)

    applications = (
        main_module.create_app(first_settings),
        main_module.create_app(second_settings),
    )
    loaded_before = [
        application.state.transcription_engine.model_holder.is_loaded
        for application in applications
    ]
    holders: list[ModelHolder] = []
    loaded: list[bool] = []

    async def run_lifespans() -> list[bool]:
        for application in applications:
            async with main_module.lifespan(application):
                holders.append(application.state.transcription_engine.model_holder)
                loaded.append(
                    application.state.transcription_engine.model_holder.is_loaded
                )
        queues = [
            queue
            for application in applications
            for queue in (
                application.state.transcription_engine.queue,
                application.state.document_engine.queue,
            )
        ]
        return list(await asyncio.gather(*(_rejects_work(queue) for queue in queues)))

    rejected_after = asyncio.run(run_lifespans())
    return {
        "loaded_before": loaded_before,
        "loaded": loaded,
        "rejected_after": rejected_after,
        "distinct": holders[0] is not holders[1],
        "kept": [
            application.state.transcription_engine.model_holder is holder
            for application, holder in zip(applications, holders, strict=True)
        ],
        "received": received
        == [first_settings.transcription(), second_settings.transcription()],
    }


def record_startup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[list[tuple[str, object]], tuple[int, object], FastAPI]:
    """Start the application with recording fakes and return events, health and app."""
    events: list[tuple[str, object]] = []

    def record_temp_dir(configured: TranscriptionConfig) -> Path:
        events.append(("temp", configured))
        return tmp_path

    monkeypatch.setattr(os, "umask", lambda mask: events.append(("umask", mask)))
    monkeypatch.setattr(
        main_module,
        "check_security_settings",
        lambda configured: events.append(("security", configured)),
    )
    monkeypatch.setattr(engine_module, "ensure_temp_dir", record_temp_dir)
    monkeypatch.setattr(
        engine_module,
        "cleanup_stale_files",
        lambda configured: events.append(("cleanup", configured)),
    )
    monkeypatch.setattr(model_module, "_build_model", lambda _config: silent_model())
    application = main_module.create_app()
    with TestClient(application) as client:
        response = client.get("/health")
    return events, (response.status_code, response.json()["loaded"]), application


def fail_startup_on_temp_dir(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[str, list[str]]:
    """Start the application with an unwritable temporary directory."""
    events: list[str] = []

    def fail_ensure_temp_dir(_configured: TranscriptionConfig) -> None:
        raise _TempDirectoryPermissionError

    def record_model(_config: TranscriptionConfig) -> object:
        events.append("model")
        return silent_model()

    monkeypatch.setattr(os, "umask", lambda _mask: 0o022)
    monkeypatch.setattr(
        main_module, "check_security_settings", lambda _configured: None
    )
    monkeypatch.setattr(engine_module, "ensure_temp_dir", fail_ensure_temp_dir)
    monkeypatch.setattr(
        engine_module,
        "cleanup_stale_files",
        lambda _configured: events.append("cleanup"),
    )
    monkeypatch.setattr(model_module, "_build_model", record_model)
    with (
        pytest.raises(PermissionError) as caught,
        TestClient(main_module.create_app()),
    ):
        pass
    return str(caught.value), events
