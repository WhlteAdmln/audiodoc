# Copyright (c) 2026 Nikolai Zelensky
"""Check that the locks pin every direct runtime requirement and carry hashes."""

from __future__ import annotations

import argparse
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

_EXACT_OPERATOR = "=="
_WILDCARD = "*"
_OPTION_SEPARATOR = " --"
_HASH_OPTION = "--hash="


@dataclass(frozen=True)
class _LockEntry:
    """The exact version of one lock entry and whether it carries a hash."""

    version: Version
    hashed: bool


def _read_project_table(path: Path) -> tuple[object, str | None]:
    """Return the [project] value of a pyproject file or the reason it is unreadable."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8")).get("project"), None
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return None, f"Cannot read {path}: {exc}"


def _load_dependency_entries(path: Path) -> tuple[list[object], str | None]:
    """Return the raw [project].dependencies entries or the reason they are unusable."""
    project_data, read_error = _read_project_table(path)
    if read_error is not None:
        return [], read_error

    return _dependency_entries(path, project_data)


def _dependency_entries(
    path: Path, project_data: object
) -> tuple[list[object], str | None]:
    """Return the dependencies array of a [project] value or why it is unusable."""
    if not isinstance(project_data, dict):
        return [], f"{path}: missing [project] table"

    raw_requirements = project_data.get("dependencies")
    if not isinstance(raw_requirements, list):
        return [], f"{path}: [project].dependencies must be an array"

    return raw_requirements, None


def _parse_project_requirement(
    path: Path, line_number: int, raw_requirement: object
) -> tuple[Requirement | None, str | None]:
    """Parse one dependency; return no requirement when it is skipped or invalid."""
    requirement, error = _requirement_from_entry(path, line_number, raw_requirement)
    if error is not None or requirement is None:
        return None, error

    if requirement.marker and not requirement.marker.evaluate():
        return None, None

    return requirement, None


def _requirement_from_entry(
    path: Path, line_number: int, raw_requirement: object
) -> tuple[Requirement | None, str | None]:
    """Parse one dependency entry; return the problem instead when it is invalid."""
    if not isinstance(raw_requirement, str):
        return None, (
            f"{path}: [project].dependencies entry {line_number} must be a string"
        )

    line = raw_requirement.strip()
    try:
        requirement = Requirement(line)
    except InvalidRequirement as exc:
        return None, (
            f"{path}: [project].dependencies entry {line_number}: "
            f"invalid requirement {line!r}: {exc}"
        )

    url_error = _direct_url_error(path, line_number, line, requirement)
    return (None, url_error) if url_error is not None else (requirement, None)


def _direct_url_error(
    path: Path, line_number: int, line: str, requirement: Requirement
) -> str | None:
    """Return an error when a dependency is a direct URL requirement."""
    if not requirement.url:
        return None
    return (
        f"{path}: [project].dependencies entry {line_number}: "
        f"direct URL requirements are not supported: {line}"
    )


def _read_project_dependencies(path: Path) -> tuple[list[Requirement], list[str]]:
    raw_requirements, load_error = _load_dependency_entries(path)
    if load_error is not None:
        return [], [load_error]

    requirements: list[Requirement] = []
    errors: list[str] = []
    for line_number, raw_requirement in enumerate(raw_requirements, start=1):
        requirement, error = _parse_project_requirement(
            path, line_number, raw_requirement
        )
        if error is not None:
            errors.append(error)
        elif requirement is not None:
            requirements.append(requirement)

    return requirements, errors


def _logical_lines(text: str) -> list[tuple[int, str]]:
    """Join backslash continuations; return each line with its first line number."""
    joined: list[tuple[int, str]] = []
    parts: list[str] = []
    first_number = 1
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        if not parts:
            first_number = line_number
        line = raw_line.split("#", maxsplit=1)[0].rstrip()
        if line.endswith("\\"):
            parts.append(line[:-1])
            continue
        parts.append(line)
        joined.append((first_number, " ".join(parts).strip()))
        parts = []
    if parts:
        joined.append((first_number, " ".join(parts).strip()))
    return joined


def _parse_lock_entry(
    path: Path, line_number: int, line: str
) -> tuple[tuple[str, _LockEntry] | None, str | None]:
    """Parse one lock line into a canonical name, an exact version and hash flag."""
    requirement_text, separator, options = line.partition(_OPTION_SEPARATOR)
    hashed = any(
        option.startswith(_HASH_OPTION) for option in f"{separator}{options}".split()
    )
    try:
        requirement = Requirement(requirement_text)
    except InvalidRequirement as exc:
        return None, f"{path}:{line_number}: invalid lock entry {line!r}: {exc}"

    version, error = _exact_version(path, line_number, requirement_text, requirement)
    if version is None:
        return None, error

    return (canonicalize_name(requirement.name), _LockEntry(version, hashed)), None


def _exact_version(
    path: Path, line_number: int, requirement_text: str, requirement: Requirement
) -> tuple[Version | None, str | None]:
    """Return the single exact version of a lock entry or the problem with it."""
    specifiers = list(requirement.specifier)
    if (
        len(specifiers) != 1
        or specifiers[0].operator != _EXACT_OPERATOR
        or _WILDCARD in specifiers[0].version
    ):
        return None, (
            f"{path}:{line_number}: lock entry must use one exact == version: "
            f"{requirement_text}"
        )

    try:
        return Version(specifiers[0].version), None
    except InvalidVersion as exc:
        return None, f"{path}:{line_number}: invalid locked version: {exc}"


def _read_lock(path: Path) -> tuple[dict[str, _LockEntry], list[str]]:
    """Return the entries of a lock by canonical name and the problems found."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return {}, [f"Cannot read {path}: {exc}"]

    return _parse_lock_text(path, text)


def _parse_lock_text(path: Path, text: str) -> tuple[dict[str, _LockEntry], list[str]]:
    """Return the entries of a lock text by canonical name and the problems found."""
    locked: dict[str, _LockEntry] = {}
    errors: list[str] = []
    for line_number, line in _logical_lines(text):
        if not line or line.startswith("-"):
            continue

        error = _add_lock_entry(path, line_number, line, locked)
        if error is not None:
            errors.append(error)

    return locked, errors


def _add_lock_entry(
    path: Path, line_number: int, line: str, locked: dict[str, _LockEntry]
) -> str | None:
    """Add one lock line to the entries; return its problem instead, if any."""
    entry, error = _parse_lock_entry(path, line_number, line)
    if entry is None:
        return error

    name, lock_entry = entry
    if name in locked:
        return f"{path}:{line_number}: duplicate lock entry for {name}"

    locked[name] = lock_entry
    return None


def _unhashed_entries(path: Path, locked: dict[str, _LockEntry]) -> list[str]:
    """Return one error for each lock entry without a hash."""
    return [
        f"{path}: {name} has no --hash"
        for name, entry in locked.items()
        if not entry.hashed
    ]


def check_lock(project_path: Path, lock_path: Path) -> list[str]:
    """Return consistency errors; an empty list means the lock is valid."""
    requirements, errors = _read_project_dependencies(project_path)
    locked, lock_errors = _read_lock(lock_path)
    errors.extend(lock_errors)

    for requirement in requirements:
        name = canonicalize_name(requirement.name)
        locked_entry = locked.get(name)
        if locked_entry is None:
            errors.append(f"Missing from lock file: {requirement.name}")
            continue
        locked_version = locked_entry.version
        if requirement.specifier and locked_version not in requirement.specifier:
            errors.append(
                f"Locked {requirement.name}=={locked_version} does not satisfy "
                f"{requirement.specifier}"
            )

    return errors


def check_hashes(lock_path: Path) -> list[str]:
    """Return errors for a lock entry without a hash; empty means fully hashed."""
    locked, errors = _read_lock(lock_path)
    errors.extend(_unhashed_entries(lock_path, locked))
    return errors


def check_hashed_lock(lock_path: Path, hashed_lock_path: Path) -> list[str]:
    """Return errors unless the hashed lock pins the lock's versions with hashes."""
    locked, errors = _read_lock(lock_path)
    hashed, hashed_errors = _read_lock(hashed_lock_path)
    errors.extend(hashed_errors)
    errors.extend(_unhashed_entries(hashed_lock_path, hashed))

    for name in sorted(locked.keys() | hashed.keys()):
        lock_entry = locked.get(name)
        hashed_entry = hashed.get(name)
        if lock_entry is None:
            errors.append(f"{hashed_lock_path}: {name} is not in {lock_path}")
        elif hashed_entry is None:
            errors.append(f"{hashed_lock_path}: {name} is missing")
        elif lock_entry.version != hashed_entry.version:
            errors.append(
                f"{hashed_lock_path}: {name}=={hashed_entry.version} differs from "
                f"{lock_path}: {name}=={lock_entry.version}"
            )

    return errors


def main() -> int:
    """Run the lock consistency check on the locks of the repository."""
    root = Path(__file__).resolve().parents[1]
    argparse.ArgumentParser(description=__doc__).parse_args()
    project = root / "pyproject.toml"
    lock = root / "requirements-lock.txt"
    release_lock = root / "requirements-release.txt"
    build_lock = root / "requirements-build.txt"

    errors = [
        *check_lock(project, lock),
        *check_hashed_lock(lock, release_lock),
        *check_hashes(build_lock),
    ]
    if errors:
        for error in errors:
            sys.stderr.write(f"ERROR: {error}\n")
        return 1

    sys.stdout.write(
        f"Locks are consistent: {project} -> {lock}, {release_lock}, {build_lock}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
