# Copyright (c) 2026 Nikolai Zelensky
"""Load OpenDocument packages and dispatch to bounded ODT/ODS/ODP extractors."""

import io
import zipfile
from collections.abc import Generator

from odf.odfmanifest import manifestlist
from odf.opendocument import load as load_odf

from audiodoc.document_engine.blocks import Block
from audiodoc.document_engine.extractors.base import DocumentContext
from audiodoc.document_engine.extractors.odf.odp import extract_odp
from audiodoc.document_engine.extractors.odf.ods import extract_ods
from audiodoc.document_engine.extractors.odf.odt import extract_odt
from audiodoc.document_engine.guards.xml_safe import check_namespaced_xml

_EXTRACTORS = {"odt": extract_odt, "ods": extract_ods, "odp": extract_odp}
MANIFEST_MEMBER = "META-INF/manifest.xml"
# The XML parts and the namespace prefixes that odfpy declares itself when a part
# lacks them, as odf.opendocument.load does before it parses a part.
_ODF_XML_PARTS = ("settings.xml", "meta.xml", "content.xml", "styles.xml")
_ODFPY_IMPLIED_PREFIXES = (
    "meta",
    "config",
    "dc",
    "style",
    "svg",
    "fo",
    "draw",
    "table",
    "form",
)
NAMESPACE_DECLARATION = " xmlns:"


def _declare_implied_prefixes(xml_part: str) -> str:
    """Add the namespace declarations that odfpy adds before parsing a part."""
    result = xml_part
    for prefix in _ODFPY_IMPLIED_PREFIXES:
        if f"{NAMESPACE_DECLARATION}{prefix}" in xml_part:
            continue
        position = result.find(NAMESPACE_DECLARATION)
        if position < 0:
            continue
        declaration = (
            f"{NAMESPACE_DECLARATION}{prefix}="
            f'"urn:oasis:names:tc:opendocument:xmlns:{prefix}:1.0"'
        )
        result = result[:position] + declaration + result[position:]
    return result


def _check_xml_parts(data: bytes) -> None:
    """Reject a package whose XML parts odfpy would fail to parse.

    odfpy prints a part that fails to parse to stdout and goes on with partial
    content, so each part it would parse is checked first with the same parser.
    """
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        manifest = manifestlist(archive.read(MANIFEST_MEMBER))
        members = set(archive.namelist())
        for part in _ODF_XML_PARTS:
            if part in manifest and part in members:
                xml_part = archive.read(part).decode("utf-8")
                check_namespaced_xml(
                    _declare_implied_prefixes(xml_part).encode("utf-8")
                )


def extract_odf(
    data: bytes, filetype: str, context: DocumentContext
) -> Generator[Block]:
    """Load an ODF package and yield the blocks of the extractor of its file type."""
    context.deadline.check()
    _check_xml_parts(data)
    document = load_odf(io.BytesIO(data))
    extractor = _EXTRACTORS.get(filetype)
    if extractor is not None:
        yield from extractor(document, context.deadline)


__all__ = ["extract_odf", "extract_odp", "extract_ods", "extract_odt"]
