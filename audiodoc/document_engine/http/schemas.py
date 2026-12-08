# Copyright (c) 2026 Nikolai Zelensky
"""Document response schema published in ``contract/openapi.json``."""

from pydantic import BaseModel, Field


class DocumentResponse(BaseModel):
    """Successful document extraction response."""

    format: str
    text: str = Field(description="Markdown: CommonMark with GFM tables.")
    characters: int
    truncated: bool = False
