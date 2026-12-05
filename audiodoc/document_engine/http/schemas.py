# Copyright (c) 2026 Nikolai Zelensky
"""Document response schema published in ``contract/openapi.json``."""

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    """Successful document extraction response."""

    format: str
    text: str
    characters: int
    truncated: bool = False
