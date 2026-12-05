# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the document response schema."""

from audiodoc.document_engine.http.schemas import DocumentResponse


def test_document_response_keeps_the_contract_field_names() -> None:
    document_text = "Ёжик в тумане №7"
    document = DocumentResponse(
        format="txt",
        text=document_text,
        characters=16,
    )
    expected_fields = {
        "format": "txt",
        "text": document_text,
        "characters": 16,
        "truncated": False,
    }

    assert document.model_dump() == expected_fields, "document fields changed"
