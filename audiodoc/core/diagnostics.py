# Copyright (c) 2026 Nikolai Zelensky
"""Result type shared by the installation diagnostic checks."""

from dataclasses import dataclass
from typing import Literal

CheckStatus = Literal["OK", "WARN", "FAIL"]
FAIL_STATUS: CheckStatus = "FAIL"


@dataclass(frozen=True, slots=True)
class DiagnosticCheck:
    """Describe the result of one system diagnostic check."""

    name: str
    status: CheckStatus
    message: str
