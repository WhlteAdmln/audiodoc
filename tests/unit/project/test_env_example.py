# Copyright (c) 2026 Nikolai Zelensky
"""Keep the documented environment template in sync with Settings."""

import ast
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SETTINGS_PATH = PROJECT_ROOT / "audiodoc" / "config" / "settings.py"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SETTING_READERS = frozenset(
    {
        "read_bool",
        "read_engines",
        "read_int",
        "read_log_level",
        "read_str",
        "read_whisper_language",
    }
)


def _read_settings_environment_names() -> set[str]:
    tree = ast.parse(SETTINGS_PATH.read_text(encoding="utf-8"))
    expected_name = "load_settings"
    load_settings = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == expected_name
    )
    names: set[str] = set()

    for node in ast.walk(load_settings):
        if not isinstance(node, ast.Call) or not node.args:
            continue

        function = node.func
        reads_environment = (
            isinstance(function, ast.Name) and function.id in _SETTING_READERS
        )

        first_argument = node.args[0]
        if (
            reads_environment
            and isinstance(first_argument, ast.Constant)
            and isinstance(first_argument.value, str)
        ):
            names.add(first_argument.value)

    return names


def _read_env_example_names() -> set[str]:
    names: set[str] = set()
    for line_number, raw_line in enumerate(
        ENV_EXAMPLE_PATH.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        key, separator, _value = line.partition("=")
        assert separator, f"Invalid .env.example line {line_number}: {raw_line!r}"
        assert _ENV_KEY_RE.fullmatch(key), (
            f"Invalid environment variable on .env.example line {line_number}: {key!r}"
        )
        assert key not in names, f"Duplicate variable in .env.example: {key}"
        names.add(key)

    return names


def test_env_example_keeps_whisper_threads_within_the_compose_cpu_limit() -> None:
    compose = (PROJECT_ROOT / "compose.yaml").read_text(encoding="utf-8")
    example = ENV_EXAMPLE_PATH.read_text(encoding="utf-8")
    cpus = float(re.findall(r"AUDIODOC_CPU_LIMIT:-([0-9.]+)", compose)[0])
    threads = int(re.findall(r"(?m)^WHISPER_CPU_THREADS=([0-9]+)$", example)[0])
    assert threads <= cpus, "Whisper must not start more threads than Compose CPUs"


def test_env_example_lists_every_settings_environment_variable() -> None:
    settings_names = _read_settings_environment_names()
    example_names = _read_env_example_names()

    missing = sorted(settings_names - example_names)

    expected_empty: list[str] = []
    assert missing == expected_empty, (
        ".env.example and audiodoc/config/settings.py are out of sync. "
        f"Missing from .env.example: {missing}"
    )


def test_env_example_matches_settings_environment_variables() -> None:
    settings_names = _read_settings_environment_names()
    example_names = _read_env_example_names()

    extra = sorted(example_names - settings_names)

    expected_empty: list[str] = []
    assert extra == expected_empty, (
        ".env.example and audiodoc/config/settings.py are out of sync. "
        f"not read by Settings: {extra}"
    )
