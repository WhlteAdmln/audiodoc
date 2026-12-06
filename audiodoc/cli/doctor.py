# Copyright (c) 2026 Nikolai Zelensky
"""The doctor command: check the audiodoc installation."""

import argparse
import os
import sys

from audiodoc.config import load_env_file
from audiodoc.core.diagnostics import FAIL_STATUS
from audiodoc.doctor import collect_doctor_checks
from audiodoc.document_engine.diagnostics import native_install_commands


def handle_doctor_command(
    _args: argparse.Namespace, _parser: argparse.ArgumentParser
) -> int:
    """Handle installation diagnostics."""
    load_env_file()
    checks = (
        collect_doctor_checks(os.environ, offline=True)
        if _args.offline
        else collect_doctor_checks(os.environ)
    )
    for check in checks:
        sys.stdout.write(f"{check.status:4} {check.name}: {check.message}\n")

    install_commands = native_install_commands(checks)
    if install_commands:
        sys.stdout.write("Install missing native tools with one of:\n")
        for distribution, command in install_commands:
            sys.stdout.write(f"  {distribution}: {command}\n")

    return 1 if any(check.status == FAIL_STATUS for check in checks) else 0
