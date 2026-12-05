# Copyright (c) 2026 Nikolai Zelensky
"""Document engine that owns its queues and native tool check."""

from audiodoc.core.errors import ServerBusyError
from audiodoc.core.work_queue import WorkQueue
from audiodoc.document_engine.config import DocumentConfig
from audiodoc.document_engine.limits import MAX_CONCURRENT_DOCUMENTS
from audiodoc.document_engine.native_tools import NativeToolsProbe


class DocumentEngine:
    """Own the document queues and the native tool check shared by requests.

    The work queue bounds the extractions that run or wait; the upload queue
    admits no more requests, uploads included, than the work queue holds. Startup
    opens the work queue; shutdown waits until the admitted work has finished.
    """

    def __init__(self, config: DocumentConfig) -> None:
        """Build the queues and the native tool check from the engine config."""
        self.config = config
        self.queue = WorkQueue(
            MAX_CONCURRENT_DOCUMENTS,
            config.max_waiting,
            error_factory=ServerBusyError,
        )
        self.uploads = WorkQueue(
            MAX_CONCURRENT_DOCUMENTS + config.max_waiting,
            0,
            error_factory=ServerBusyError,
        )
        self.probe = NativeToolsProbe()

    async def startup(self) -> None:
        """Open the work queue for a new application lifespan."""
        self.queue.start()

    async def shutdown(self) -> None:
        """Reject new work and wait until the admitted work has finished."""
        await self.queue.shutdown()

    async def readiness(self) -> dict[str, object]:
        """Return which native tools and Tesseract languages are installed.

        Raises:
            DiagnosticsTimeoutError: If the native tool check does not finish in time.

        """
        native_tools = await self.probe.status()
        return {
            "tesseract": native_tools.tesseract is not None,
            "languages": list(native_tools.languages),
            "djvulibre": native_tools.djvulibre,
        }
