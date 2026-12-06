# Copyright (c) 2026 Nikolai Zelensky
"""Argument parser of the audiodoc command-line interface."""

import argparse
from pathlib import Path

from audiodoc.env_readers import DEFAULT_HOST, MAX_PORT
from audiodoc.service import SYSTEM_MODE, USER_MODE
from audiodoc.transcription_engine.cli import add_init_arguments, add_model_arguments


def parse_port(value: str) -> int:
    """Parse a TCP port number."""
    try:
        port = int(value)
    except ValueError as error:
        message = "Port must be an integer."
        raise argparse.ArgumentTypeError(message) from error

    if not 1 <= port <= MAX_PORT:
        message = f"Port must be between 1 and {MAX_PORT}."
        raise argparse.ArgumentTypeError(message)

    return port


def _parse_host(value: str) -> str:
    """Validate a hostname or IP address used for server binding."""
    if not value.strip() or any(character.isspace() for character in value):
        message = "Host must be a non-empty hostname or IP address."
        raise argparse.ArgumentTypeError(message)
    return value


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(prog="audiodoc")
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="Run the API server.")
    run_parser.add_argument("--host", type=_parse_host)
    run_parser.add_argument("--port", type=parse_port)
    run_parser.add_argument("--env-file", type=Path)

    commands.add_parser("version", help="Show the installed version.")
    doctor_parser = commands.add_parser(
        "doctor", help="Check the audiodoc installation."
    )
    doctor_parser.add_argument(
        "--offline",
        action="store_true",
        help="Require the model to be available locally.",
    )

    init_parser = commands.add_parser("init", help="Create a protected .env file.")
    add_init_arguments(init_parser)
    init_parser.add_argument("--host", type=_parse_host, default=DEFAULT_HOST)
    init_parser.add_argument("--port", type=parse_port, default=8000)
    init_parser.add_argument("--force", action="store_true")

    pair_parser = commands.add_parser(
        "pair", help="Print the settings a client needs to connect."
    )
    pair_parser.add_argument("--url")

    model_parser = commands.add_parser("model", help="Manage Whisper models.")
    add_model_arguments(model_parser)

    config_parser = commands.add_parser(
        "config", help="Inspect application configuration."
    )
    config_commands = config_parser.add_subparsers(dest="config_command", required=True)
    config_commands.add_parser("check", help="Validate configuration.")

    service_parser = commands.add_parser("service", help="Manage the systemd service.")
    service_commands = service_parser.add_subparsers(
        dest="service_command", required=True
    )
    install_parser = service_commands.add_parser(
        "install", help="Render or install a systemd unit."
    )
    mode_group = install_parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--user", dest="service_mode", action="store_const", const=USER_MODE
    )
    mode_group.add_argument(
        "--system", dest="service_mode", action="store_const", const=SYSTEM_MODE
    )
    install_parser.set_defaults(service_mode=USER_MODE)
    install_parser.add_argument("--print", dest="print_unit", action="store_true")
    install_parser.add_argument("--force", action="store_true")

    return parser
