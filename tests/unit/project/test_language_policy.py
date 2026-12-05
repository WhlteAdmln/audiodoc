# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the project language policy."""

import ast
import io
import tokenize
import unicodedata
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
AUDIODOC_ROOT = PROJECT_ROOT / "audiodoc"
TESTS_ROOT = PROJECT_ROOT / "tests"
RUSSIAN_MESSAGES_PATHS = (
    Path("audiodoc/core/messages.py"),
    Path("audiodoc/document_engine/messages.py"),
    Path("audiodoc/transcription_engine/messages.py"),
)


def _contains_cyrillic(value: str) -> bool:
    return any(
        unicodedata.name(character, "").startswith("CYRILLIC") for character in value
    )


def _find_violations(path: Path) -> set[str]:
    source = path.read_text(encoding="utf-8")
    relative_path = path.relative_to(PROJECT_ROOT)
    violations: set[str] = set()

    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT and _contains_cyrillic(token.string):
            violations.add("comment")

    syntax_tree = ast.parse(source, filename=str(relative_path))

    for node in ast.walk(syntax_tree):
        if isinstance(
            node,
            (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
        ):
            docstring = ast.get_docstring(node, clean=False)
            if docstring is not None and _contains_cyrillic(docstring):
                violations.add("docstring")

        expected_parts = "audiodoc"
        if (
            relative_path.parts[0] == expected_parts
            and relative_path not in RUSSIAN_MESSAGES_PATHS
            and isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and _contains_cyrillic(node.value)
        ):
            violations.add("string literal")

    return violations


def _collect_violations() -> dict[str, set[str]]:
    violations_by_path: dict[str, set[str]] = {}

    for root in (AUDIODOC_ROOT, TESTS_ROOT):
        for path in sorted(root.rglob("*.py")):
            violations = _find_violations(path)
            if violations:
                relative_path = path.relative_to(PROJECT_ROOT).as_posix()
                violations_by_path[relative_path] = violations

    return violations_by_path


def test_python_language_policy_is_clean() -> None:
    violations = _collect_violations()
    details = ", ".join(
        f"{path} ({', '.join(sorted(reasons))})"
        for path, reasons in sorted(violations.items())
    )

    expected_empty = {}
    assert violations == expected_empty, (
        f"Python files violate the language policy: {details}"
    )
