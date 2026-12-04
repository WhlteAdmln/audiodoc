# Copyright (c) 2026 Nikolai Zelensky
"""The run command: start the API server."""

import argparse
import logging
import os
from pathlib import Path

import uvicorn

from audiodoc.config import (
    ConfigError,
    load_env_file,
    load_server_address,
    load_settings,
)
from audiodoc.logging_setup import configure_logging, split_secrets
from audiodoc.system_diagnostics import binds_all_interfaces

# The package name keeps the logger name the command had before the split.
logger = logging.getLogger(__package__)


def handle_run_command(
    args: argparse.Namespace, parser: argparse.ArgumentParser
) -> int:
    """Handle the run command."""
    try:
        _run_server(args.host, args.port, args.env_file)
    except ConfigError as error:
        parser.error(str(error))
    return 0


def _run_server(host: str | None, port: int | None, env_file: Path | None) -> None:
    """Load configuration, configure logging, and start Uvicorn.

    Uvicorn gets no logging configuration of its own, so its records reach the root
    handlers with their format, request ID, redaction and level.
    """
    try:
        load_env_file(env_file)
    except FileNotFoundError as error:
        raise ConfigError([str(error)]) from error
    configured_settings = load_settings(os.environ)
    configured_host, configured_port = load_server_address(os.environ)
    resolved_host = host or configured_host
    resolved_port = configured_port if port is None else port

    configured_secrets = split_secrets(
        configured_settings.AUDIODOC_AUDIO_KEY,
        configured_settings.AUDIODOC_DOCUMENT_KEY,
    )
    configure_logging(configured_settings.LOG_LEVEL, configured_secrets)

    if binds_all_interfaces(resolved_host):
        logger.warning(
            "SECURITY WARNING: Binding to %s exposes audiodoc on all "
            "network interfaces. Ensure API keys and firewall rules are configured.",
            resolved_host,
        )

    uvicorn.run(
        "audiodoc.main:create_app",
        factory=True,
        host=resolved_host,
        port=resolved_port,
        server_header=False,
        log_config=None,
    )
