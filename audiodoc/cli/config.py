# Copyright (c) 2026 Nikolai Zelensky
"""The config command: inspect application configuration."""

import argparse
import os
import sys
from collections.abc import Mapping

from audiodoc.api.auth import check_security_settings
from audiodoc.config import (
    ENGINE_NAMES,
    ConfigError,
    Settings,
    load_engines,
    load_env_file,
    load_server_address,
    load_settings,
)
from audiodoc.env_readers import get_bool

CONFIG_CHECK_COMMAND = "check"


def handle_config_command(
    args: argparse.Namespace, _parser: argparse.ArgumentParser
) -> int:
    """Handle configuration inspection commands."""
    if args.config_command == CONFIG_CHECK_COMMAND:
        load_env_file()
        problems = _configuration_problems(os.environ)
        if problems:
            sys.stdout.write("Configuration has problems:\n")
            for problem in problems:
                sys.stdout.write(f"- {problem}\n")
            return 1
        sys.stdout.write("Configuration is valid.\n")
        return 0
    return 2


def _configuration_problems(environ: Mapping[str, str]) -> list[str]:
    """Collect configuration and security problems without exposing secrets."""
    problems: list[str] = []
    try:
        configured_settings = load_settings(environ)
    except ConfigError as error:
        problems.extend(_without_values(error))
        configured_settings = _settings_for_security_check(environ)

    try:
        load_server_address(environ)
    except ConfigError as error:
        problems.extend(_without_values(error))

    try:
        check_security_settings(configured_settings)
    except RuntimeError as error:
        problems.append(str(error))

    return problems


def _without_values(error: ConfigError) -> list[str]:
    """Return the validation messages without the configured values they quote."""
    return [message.partition(" Got:")[0] for message in error.errors]


def _settings_for_security_check(environ: Mapping[str, str]) -> Settings:
    """Build the authentication settings even when other settings are invalid."""
    audio_key = environ.get("AUDIODOC_AUDIO_KEY", "").strip()
    document_key = environ.get("AUDIODOC_DOCUMENT_KEY", "").strip()

    try:
        allow_unauthenticated = get_bool("ALLOW_UNAUTHENTICATED", environ=environ)
    except ValueError:
        allow_unauthenticated = False

    try:
        engines = load_engines(environ)
    except ConfigError:
        engines = ENGINE_NAMES

    return Settings(
        AUDIODOC_ENGINES=engines,
        AUDIODOC_AUDIO_KEY=audio_key,
        AUDIODOC_DOCUMENT_KEY=document_key,
        ALLOW_UNAUTHENTICATED=allow_unauthenticated,
    )
