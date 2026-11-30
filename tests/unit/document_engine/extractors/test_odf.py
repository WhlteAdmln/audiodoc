# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors odf."""

import pytest

from audiodoc.document_engine.extractors.odf import extract_odf
from audiodoc.errors.documents import DocumentRejectedError
from tests.support.builders import create_odt
from tests.support.odf_documents import replace_member


def test_unknown_odf_type_returns_empty_text() -> None:
    expected_empty = ""
    assert extract_odf(create_odt(), "unknown") == expected_empty, (
        "expected an empty string"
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
        extract_odf(data, "odt")

    expected_message = "Некорректный XML-документ"
    assert str(caught.value) == expected_message, "a malformed ODF part was accepted"


def test_keeps_malformed_part_out_of_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    content = (
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument'
        ':xmlns:office:1.0"><office:body>Личные данные клиента'
    ).encode()
    data = replace_member(create_odt(), "content.xml", content)

    with pytest.raises(DocumentRejectedError):
        extract_odf(data, "odt")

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

    expected_text = "Смета на ремонт"
    assert extract_odf(data, "odt") == expected_text, (
        "a part with odfpy implied prefixes was rejected"
    )


def test_extracts_nothing_from_part_without_namespace_declarations() -> None:
    content = (
        b"<document-content><body><text>plain 2031</text></body></document-content>"
    )
    data = replace_member(create_odt(), "content.xml", content)

    expected_empty = ""
    assert extract_odf(data, "odt") == expected_empty, (
        "a part without ODF namespaces produced text"
    )
