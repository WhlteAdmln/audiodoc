# Copyright (c) 2026 Nikolai Zelensky
"""Check that local Markdown links and their anchors exist."""

from __future__ import annotations

import html
import re
from typing import TYPE_CHECKING
from urllib.parse import unquote, urlsplit

from scripts.docs_checks.markdown import display_path, markdown_files, without_code

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

_SLUG_PUNCTUATION = "-_ "
_INLINE_LINK_RE = re.compile(r"!?\[[^\]]+\]\(\s*(?:<([^>]+)>|([^\s)]+))")
_REFERENCE_LINK_RE = re.compile(r"(?m)^\s*\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))")
_HTML_LINK_RE = re.compile(
    r"""\b(?:href|src)\s*=\s*(['"])(.*?)\1""",
    re.IGNORECASE,
)
_HTML_ID_RE = re.compile(
    r"""\b(?:id|name)\s*=\s*(['"])(.*?)\1""",
    re.IGNORECASE,
)


def _heading_slug(heading: str) -> str:
    """Convert a Markdown heading into a GitHub-style anchor."""
    heading = html.unescape(heading)
    heading = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", heading)
    heading = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading)
    heading = re.sub(r"<[^>]+>", "", heading)
    heading = re.sub(r"[`*_~]", "", heading).lower()
    slug = "".join(
        character
        for character in heading
        if character.isalnum() or character in _SLUG_PUNCTUATION
    )
    return re.sub(r"\s+", "-", slug).strip("-")


def _anchor_names(path: Path) -> set[str]:
    """Collect heading and explicit HTML anchors from a document."""
    text = without_code(path.read_text(encoding="utf-8"))
    anchors: set[str] = set()
    counts: dict[str, int] = {}

    for line in text.splitlines():
        match = re.match(
            r"^ {0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$",
            line,
        )
        if match is None:
            continue

        slug = _heading_slug(match.group(1))
        if not slug:
            continue

        count = counts.get(slug, 0)
        anchors.add(slug if count == 0 else f"{slug}-{count}")
        counts[slug] = count + 1

    anchors.update(
        html.unescape(match.group(2)) for match in _HTML_ID_RE.finditer(text)
    )
    return anchors


def _link_targets(text: str) -> Iterator[tuple[str, int]]:
    """Extract Markdown and HTML link targets with their source lines."""
    cleaned = without_code(text)

    for pattern in (_INLINE_LINK_RE, _REFERENCE_LINK_RE):
        for match in pattern.finditer(cleaned):
            target = match.group(1) or match.group(2)
            line = cleaned.count("\n", 0, match.start()) + 1
            yield html.unescape(target), line

    for match in _HTML_LINK_RE.finditer(cleaned):
        line = cleaned.count("\n", 0, match.start()) + 1
        yield html.unescape(match.group(2)), line


def _check_link_target(
    source: Path,
    target: str,
    line_number: int,
    root: Path,
    anchor_cache: dict[Path, set[str]],
) -> str | None:
    """Return an error for a broken local link or anchor."""
    parsed = urlsplit(target)
    if parsed.scheme or target.startswith("//"):
        return None

    destination = _link_destination(source, unquote(parsed.path), root)
    location = f"{display_path(source, root)}:{line_number}"
    if not destination.exists():
        return f"{location}: broken link '{target}'"

    return _missing_anchor_error(
        location, destination, unquote(parsed.fragment), root, anchor_cache
    )


def _link_destination(source: Path, target_path: str, root: Path) -> Path:
    """Resolve a local link path against its source document or the root."""
    if not target_path:
        return source
    if target_path.startswith("/"):
        return root / target_path.lstrip("/")
    return source.parent / target_path


def _missing_anchor_error(
    location: str,
    destination: Path,
    fragment: str,
    root: Path,
    anchor_cache: dict[Path, set[str]],
) -> str | None:
    """Return an error when a fragment names no anchor of a Markdown or HTML file."""
    if not fragment or destination.suffix.lower() not in {".md", ".html", ".htm"}:
        return None

    if destination not in anchor_cache:
        anchor_cache[destination] = _anchor_names(destination)

    if fragment in anchor_cache[destination]:
        return None

    destination_name = display_path(destination, root)
    return f"{location}: missing anchor '#{fragment}' in '{destination_name}'"


def check_markdown_links(root: Path) -> list[str]:
    """Check local Markdown, HTML, and reference links and their anchors."""
    errors: list[str] = []
    anchor_cache: dict[Path, set[str]] = {}

    for source in markdown_files(root):
        text = source.read_text(encoding="utf-8")
        for target, line_number in _link_targets(text):
            error = _check_link_target(
                source,
                target,
                line_number,
                root,
                anchor_cache,
            )
            if error is not None:
                errors.append(error)

    return errors
