# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors odf."""

from io import BytesIO
from pathlib import Path

import pytest
from defusedxml.common import EntitiesForbidden
from odf.opendocument import OpenDocumentText
from odf.text import P

from audiodoc.core.deadline import Deadline
from audiodoc.document_engine.blocks import Block, Paragraph
from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.odf import extract_odf
from tests.support.document_engine.archive_rewrites import replace_member
from tests.support.document_engine.builders import create_ocr_image, create_odt
from tests.support.document_engine.hostile_documents import with_external_entity


def _blocks(data: bytes, filetype: str) -> list[Block]:
    return list(extract_odf(data, filetype, DocumentContext(Deadline(10), "akte.odt")))


def test_unknown_odf_type_yields_no_blocks() -> None:
    expected_empty: list[Block] = []
    assert _blocks(create_odt(), "unknown") == expected_empty, (
        "an unknown ODF type yielded blocks"
    )


@pytest.mark.parametrize(
    "content",
    [
        (
            '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument'
            ':xmlns:office:1.0"><office:body><office:text>Секретный отчёт'
        ).encode(),
        (
            '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument'
            ':xmlns:office:1.0"><office:body><text:p>Пароль 4417</text:p>'
            "</office:body></office:document-content>"
        ).encode(),
    ],
    ids=["unclosed-tag", "unbound-prefix"],
)
def test_rejects_package_with_malformed_xml_part(content: bytes) -> None:
    data = replace_member(create_odt(), "content.xml", content)

    with pytest.raises(DocumentRejectedError) as caught:
        _blocks(data, "odt")

    expected_message = "Некорректный XML-документ"
    assert str(caught.value) == expected_message, "a malformed ODF part was accepted"


def test_keeps_malformed_part_out_of_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    content = (
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument'
        ':xmlns:office:1.0"><office:body>Личные данные клиента'
    ).encode()
    data = replace_member(create_odt(), "content.xml", content)

    with pytest.raises(DocumentRejectedError):
        _blocks(data, "odt")

    expected_empty = ""
    assert capsys.readouterr().out == expected_empty, "document content reached stdout"


def test_extracts_part_that_relies_on_implied_prefixes() -> None:
    content = (
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument'
        ':xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns'
        ':text:1.0"><office:automatic-styles><style:style style:name="P9"'
        ' style:family="paragraph"/></office:automatic-styles><office:body>'
        "<office:text><text:p>Смета на ремонт</text:p></office:text></office:body>"
        "</office:document-content>"
    ).encode()
    data = replace_member(create_odt(), "content.xml", content)

    expected_blocks: list[Block] = [Paragraph("Смета на ремонт")]
    assert _blocks(data, "odt") == expected_blocks, (
        "a part with odfpy implied prefixes was rejected"
    )


def test_extracts_nothing_from_part_without_namespace_declarations() -> None:
    content = (
        b"<document-content><body><text>plain 2031</text></body></document-content>"
    )
    data = replace_member(create_odt(), "content.xml", content)

    expected_empty: list[Block] = []
    assert _blocks(data, "odt") == expected_empty, (
        "a part without ODF namespaces produced text"
    )


@pytest.mark.parametrize(
    ("member", "target"),
    [
        ("content.xml", "Document engine works!"),
        ("styles.xml", "<office:styles"),
    ],
)
def test_refuses_part_with_an_external_entity(
    tmp_path: Path, member: str, target: str
) -> None:
    entity_name = "leak"
    secret = tmp_path / "hosts"
    secret.write_text("10.0.7.3 vault", encoding="utf-8")
    data = with_external_entity(create_odt(), member, target, secret)

    with pytest.raises(EntitiesForbidden) as caught:
        _blocks(data, "odt")

    assert caught.value.name == entity_name, "the external entity was not refused"


def test_extracts_text_of_a_package_with_a_picture() -> None:
    document = OpenDocumentText()
    document.text.addElement(P(text="Фото отчёта №5"))
    document.addPicture("Pictures/photo.png", "image/png", create_ocr_image())
    output = BytesIO()
    document.save(output)

    blocks = _blocks(output.getvalue(), "odt")

    expected_blocks: list[Block] = [Paragraph("Фото отчёта №5")]
    assert blocks == expected_blocks, "a package with a picture lost its text"
