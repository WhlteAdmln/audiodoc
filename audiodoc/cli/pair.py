# Copyright (c) 2026 Nikolai Zelensky
"""The pair command: print the settings a client needs to connect."""

import argparse
import sys

from dotenv import dotenv_values

from audiodoc.config import key_names, load_engines
from audiodoc.core.keys import split_keys
from audiodoc.env_readers import DEFAULT_HOST, get_home_dir
from audiodoc.system_diagnostics import IPV6_HOST_MARKER, binds_all_interfaces

_KEY_LABELS = {
    "AUDIODOC_AUDIO_KEY": "Audio key",
    "AUDIODOC_DOCUMENT_KEY": "Document key",
}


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
    engines = load_engines({name: value or "" for name, value in values.items()})
    keys = {name: split_keys(values.get(name) or "") for name in key_names(engines)}
    missing = [name for name, found in keys.items() if not found]
    if missing:
        message = (
            "Missing API keys in the audiodoc .env file: " + ", ".join(missing) + "."
        )
        raise ValueError(message)

    base_url = url
    if base_url is None:
        host = _client_host(values.get("AUDIODOC_HOST") or DEFAULT_HOST)
        port = values.get("AUDIODOC_PORT") or "8000"
        base_url = f"http://{host}:{port}"

    return f"Base URL: {base_url}\n" + "".join(
        f"{_KEY_LABELS[name]}: {found[-1]}\n" for name, found in keys.items()
    )


def _client_host(host: str) -> str:
    """Return the host a client connects to for the configured bind host."""
    if binds_all_interfaces(host):
        host = DEFAULT_HOST
    elif IPV6_HOST_MARKER in host and not host.startswith("["):
        host = f"[{host}]"
    return host
