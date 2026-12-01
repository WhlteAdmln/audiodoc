# Copyright (c) 2026 Nikolai Zelensky
"""The pair command: print the settings a client needs to connect."""

import argparse
import sys
from collections.abc import Mapping

from dotenv import dotenv_values

from audiodoc.env_readers import DEFAULT_HOST, get_home_dir, split_keys
from audiodoc.system_diagnostics import IPV6_HOST_MARKER, binds_all_interfaces


def handle_pair_command(
    args: argparse.Namespace, parser: argparse.ArgumentParser
) -> int:
    """Handle the pair command."""
    try:
        snippet = _build_pair_configuration(args.url)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    sys.stdout.write(snippet)
    return 0


def _build_pair_configuration(url: str | None) -> str:
    """Build the labeled connection values that any client can map to its settings."""
    env_path = get_home_dir() / ".env"
    if not env_path.is_file():
        message = (
            f"Configuration file not found: {env_path}. Run 'audiodoc init' first."
        )
        raise FileNotFoundError(message)

    values = dotenv_values(env_path)
    audio_keys = split_keys(values.get("AUDIODOC_AUDIO_KEY") or "")
    document_keys = split_keys(values.get("AUDIODOC_DOCUMENT_KEY") or "")
    if not audio_keys or not document_keys:
        message = "Both API keys must be set in the audiodoc .env file."
        raise ValueError(message)

    base_url = url if url is not None else _default_base_url(values)
    return (
        f"Base URL: {base_url}\n"
        f"Audio key: {audio_keys[-1]}\n"
        f"Document key: {document_keys[-1]}\n"
    )


def _default_base_url(values: Mapping[str, str | None]) -> str:
    """Build the base URL from the host and port stored in the .env file."""
    host = values.get("AUDIODOC_HOST") or DEFAULT_HOST
    port = values.get("AUDIODOC_PORT") or "8000"
    if binds_all_interfaces(host):
        host = DEFAULT_HOST
    elif IPV6_HOST_MARKER in host and not host.startswith("["):
        host = f"[{host}]"
    return f"http://{host}:{port}"
