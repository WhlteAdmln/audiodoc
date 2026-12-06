# Copyright (c) 2026 Nikolai Zelensky
"""Command-line parts of the transcription engine: model downloads and init options."""

import argparse
import importlib
import sys
from pathlib import Path

from audiodoc.transcription_engine.diagnostics import CUDA_DEVICE
from audiodoc.transcription_engine.model_revisions import (
    MODEL_REVISIONS,
    InstalledModel,
    remove_revision_marker,
    write_revision_marker,
)

LINE_FEED = "\n"
CARRIAGE_RETURN = "\r"
SUPPORTED_MODEL_NAMES = tuple(MODEL_REVISIONS)


def _parse_compute_type(value: str) -> str:
    """Reject empty compute types and line breaks."""
    if not value or LINE_FEED in value or CARRIAGE_RETURN in value:
        message = "Compute type must be a non-empty single-line value."
        raise argparse.ArgumentTypeError(message)
    return value


def add_init_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the Whisper options of the init command."""
    parser.add_argument("--model", choices=SUPPORTED_MODEL_NAMES, default="small")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--compute-type", type=_parse_compute_type)


def env_lines(args: argparse.Namespace) -> tuple[str, ...]:
    """Return the Whisper settings that the init command writes."""
    compute_type = args.compute_type or (
        "float16" if args.device == CUDA_DEVICE else "int8"
    )
    return (
        f"WHISPER_MODEL_SIZE={args.model}",
        f"WHISPER_DEVICE={args.device}",
        f"WHISPER_COMPUTE_TYPE={compute_type}",
        "WHISPER_OFFLINE=false",
    )


def add_model_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the subcommands of the model command."""
    model_commands = parser.add_subparsers(dest="model_command", required=True)
    download_parser = model_commands.add_parser(
        "download", help="Download a Whisper model."
    )
    download_parser.add_argument(
        "--name", choices=SUPPORTED_MODEL_NAMES, default="small"
    )
    download_parser.add_argument("--dir", dest="directory", type=Path)


def handle_model_command(
    args: argparse.Namespace, parser: argparse.ArgumentParser, models: Path
) -> int:
    """Handle model management commands, downloading into models by default."""
    model_directory = args.directory or (models / args.name)
    try:
        model_path = _download_model(args.name, model_directory)
    except ImportError as error:
        parser.error(f"Could not import faster-whisper: {error}")
    sys.stdout.write(f"Model downloaded to: {model_path}\n")
    return 0


def _download_model(name: str, directory: Path) -> Path:
    """Download a supported Whisper model at its pinned revision."""
    directory.mkdir(parents=True, exist_ok=True)
    remove_revision_marker(directory)
    download_model = importlib.import_module("faster_whisper.utils").download_model
    revision = MODEL_REVISIONS[name]
    downloaded_path = download_model(name, output_dir=str(directory), revision=revision)
    write_revision_marker(directory, InstalledModel(name, revision))
    return Path(downloaded_path)
