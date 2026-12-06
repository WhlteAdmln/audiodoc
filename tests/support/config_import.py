# Copyright (c) 2026 Nikolai Zelensky
"""Child-process probe of the extractor libraries that importing audiodoc.config loads.

The probe runs in a spawned process that imports this module to find its target, so
it must not import audiodoc itself.
"""

import importlib
import sys

_EXTRACTOR_LIBRARIES = frozenset(
    {"docx", "numpy", "openpyxl", "PIL", "pptx", "pymupdf"}
)


def loaded_extractor_libraries() -> list[str]:
    """Import audiodoc.config and return the extractor libraries it loaded."""
    importlib.import_module("audiodoc.config")
    return sorted(_EXTRACTOR_LIBRARIES & sys.modules.keys())
