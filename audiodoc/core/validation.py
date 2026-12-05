# Copyright (c) 2026 Nikolai Zelensky
"""Type checks shared by the validated constructors of the kernel and the engines."""


def is_integer(value: object) -> bool:
    """Return whether the value is an ``int`` and not a ``bool``."""
    return isinstance(value, int) and not isinstance(value, bool)
