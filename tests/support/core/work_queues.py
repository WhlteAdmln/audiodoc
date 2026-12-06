# Copyright (c) 2026 Nikolai Zelensky
"""Build work queues and measure their capacity through the public admission API."""

import asyncio
from dataclasses import dataclass

from audiodoc.core.errors import ServerBusyError
from audiodoc.core.work_queue import WorkQueue


@dataclass(frozen=True)
class QueueCapacity:
    """Describe how many callers a queue admitted before it refused one."""

    active: int
    waiting: int


async def _hold_slot(
    queue: WorkQueue, release: asyncio.Event, entered: list[None]
) -> None:
    async with queue.slot():
        entered.append(None)
        await release.wait()


async def _measure(queue: WorkQueue, attempts: int) -> QueueCapacity:
    release = asyncio.Event()
    admitted: list[asyncio.Task[None]] = []
    entered: list[None] = []
    for _ in range(attempts):
        task = asyncio.create_task(_hold_slot(queue, release, entered))
        await asyncio.sleep(0)
        if task.done():
            task.exception()
            break
        admitted.append(task)
    capacity = QueueCapacity(
        active=len(entered),
        waiting=len(admitted) - len(entered),
    )
    release.set()
    await asyncio.gather(*admitted)
    return capacity


def measure_capacity(queue: WorkQueue, attempts: int = 64) -> QueueCapacity:
    """Fill a queue until it refuses a caller and report what it admitted."""
    return asyncio.run(_measure(queue, attempts))


def open_queue() -> WorkQueue:
    """Return a work queue that admits one request at a time."""
    return WorkQueue(workers=1, max_waiting=0, error_factory=ServerBusyError)


def closed_queue() -> WorkQueue:
    """Return a work queue that is already shut down."""
    queue = WorkQueue(workers=1, max_waiting=0, error_factory=ServerBusyError)
    asyncio.run(queue.shutdown())
    return queue
