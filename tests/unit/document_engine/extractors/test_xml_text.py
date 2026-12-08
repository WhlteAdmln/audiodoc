# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors xml text."""

import pytest

from audiodoc.core import deadline as deadline_module
from audiodoc.core.deadline import Deadline, DeadlineExceededError
from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.xml_text import extract_xml_text
from tests.support.core.clock import FakeMonotonicClock


def _blocks(data: bytes) -> list[Block]:
    return list(extract_xml_text(data, DocumentContext(Deadline(10), "daten.xml")))


def _paragraphs(*texts: str) -> list[Block]:
    return [Paragraph(text) for text in texts]


def test_extracts_element_text_in_document_order() -> None:
    data = b"<root>root text<child>child text</child></root>"

    blocks = _blocks(data)

    expected_blocks = _paragraphs("root text", "child text")
    assert blocks == expected_blocks, "element text is missing or out of order"


def test_keeps_tail_text_after_a_child_element() -> None:
    data = b"<note><em>Grieg</em> wrote it in 1874</note>"

    blocks = _blocks(data)

    expected_blocks = _paragraphs("Grieg", "wrote it in 1874")
    assert blocks == expected_blocks, "tail text after a child element was dropped"


def test_orders_nested_tail_text_after_the_inner_elements() -> None:
    data = b"<p>Os<q>Bergen<i>7th</i>fjord</q>Troldhaugen</p>"

    blocks = _blocks(data)

    expected_blocks = _paragraphs("Os", "Bergen", "7th", "fjord", "Troldhaugen")
    assert blocks == expected_blocks, "nested tail text is out of document order"


def test_skips_comments_instructions_and_blank_nodes_but_keeps_cdata() -> None:
    data = (
        b"<r><?php system('id'); ?><!-- \xd0\xbf\xd0\xb0\xd1\x80\xd0\xbe\xd0\xbb\xd1"
        b"\x8c -->\xd1\x82\xd0\xb5\xd0\xba\xd1\x81\xd1\x82<![CDATA[<b>]]>"
        b"<e>\n\t </e></r>"
    )

    blocks = _blocks(data)

    expected_blocks = _paragraphs("текст<b>")
    assert blocks == expected_blocks, "markup other than text reached the result"


def test_reads_deeply_nested_elements() -> None:
    depth = 20_000
    data = b"<a>" * depth + b"deep" + b"</a>" * depth

    blocks = _blocks(data)

    expected_blocks = _paragraphs("deep")
    assert blocks == expected_blocks, "deep nesting broke extraction"


def test_rejects_entity_declarations() -> None:
    data = b'<!DOCTYPE root [<!ENTITY x "expanded">]><root>&x;</root>'

    with pytest.raises(DocumentRejectedError) as caught:
        _blocks(data)

    expected_message = "XML содержит запрещённые конструкции"
    assert str(caught.value) == expected_message, "entities were not rejected"


def test_strips_the_text_of_a_node() -> None:
    blocks = _blocks("<город>\n  Тромсё 69°N  \n</город>".encode())

    expected_blocks = _paragraphs("Тромсё 69°N")
    assert blocks == expected_blocks, "the whitespace around a text node was kept"


def test_yields_nothing_for_a_document_without_text() -> None:
    blocks = _blocks(b"<archive><entry id='17'/> </archive>")

    expected_empty: list[Block] = []
    assert blocks == expected_empty, "a document without text yielded a block"


def test_stops_when_the_deadline_has_expired(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = FakeMonotonicClock()
    monkeypatch.setattr(deadline_module, "time", clock)
    context = DocumentContext(Deadline(1), "spaet.xml")
    clock.advance(1.5)

    with pytest.raises(DeadlineExceededError) as caught:
        list(extract_xml_text(b"<root>late</root>", context))

    expected_message = "processing deadline exceeded"
    assert str(caught.value) == expected_message, "the expired deadline was ignored"
