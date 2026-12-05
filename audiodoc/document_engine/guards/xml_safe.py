# Copyright (c) 2026 Nikolai Zelensky
"""Parse untrusted XML while rejecting DTD and entity declarations."""

from __future__ import annotations

import io
from typing import TYPE_CHECKING
from xml.sax import SAXParseException, handler
from xml.sax.xmlreader import InputSource

from defusedxml import ElementTree as SafeElementTree
from defusedxml import sax as safe_sax
from defusedxml.common import DefusedXmlException

from audiodoc.document_engine.errors.documents import DocumentRejectedError
from audiodoc.document_engine.messages import ERROR_MESSAGES

if TYPE_CHECKING:
    from xml.etree.ElementTree import Element


class _ForbiddenXmlConstructsError(DocumentRejectedError):
    """Raised when XML contains forbidden declarations."""

    public_message = ERROR_MESSAGES["xml_forbidden_constructs"]


class _MalformedXmlDocumentError(DocumentRejectedError):
    """Raised when an XML document cannot be parsed."""

    public_message = ERROR_MESSAGES["malformed_xml_document"]


def parse_xml(data: bytes) -> Element[str]:
    """Parse XML bytes with DTD and external entity processing disabled.

    Args:
        data: Complete XML document bytes.

    Returns:
        The parsed root element.

    Raises:
        DocumentRejectedError: If DTD/entities are present or XML is malformed.
        MemoryError: If the parser runs out of memory.
        RecursionError: If the parser exceeds the recursion limit.

    """
    try:
        return SafeElementTree.fromstring(
            data, forbid_dtd=True, forbid_entities=True, forbid_external=True
        )
    except DefusedXmlException as error:
        raise _ForbiddenXmlConstructsError from error
    except (MemoryError, RecursionError):
        # Resource exhaustion is not a property of the document markup.
        raise
    except Exception as error:
        # ElementTree parse errors and parser-level failures must not escape
        # with implementation details; the caller only needs a safe rejection.
        raise _MalformedXmlDocumentError from error


def check_namespaced_xml(data: bytes) -> None:
    """Check that XML bytes parse with the namespace-aware defusedxml SAX parser.

    The parser keeps the defusedxml defaults, so an entity declaration raises
    ``DefusedXmlException`` as it would in a library that uses the same parser.

    Args:
        data: Complete XML document bytes.

    Raises:
        DocumentRejectedError: If the XML is not well-formed or uses an unbound
            namespace prefix.

    """
    parser = safe_sax.make_parser()
    parser.setFeature(handler.feature_namespaces, state=True)
    parser.setFeature(handler.feature_external_ges, state=False)
    parser.setContentHandler(handler.ContentHandler())
    parser.setErrorHandler(handler.ErrorHandler())
    source = InputSource()
    source.setByteStream(io.BytesIO(data))
    try:
        parser.parse(source)
    except SAXParseException as error:
        raise _MalformedXmlDocumentError from error
