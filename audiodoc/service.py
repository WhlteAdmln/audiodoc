# Copyright (c) 2026 Nikolai Zelensky
"""Systemd service unit rendering and installation."""

import ipaddress
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, NamedTuple

from dotenv import dotenv_values

from audiodoc.env_readers import resolve_temp_dir

ServiceMode = Literal["user", "system"]
USER_MODE: ServiceMode = "user"
SYSTEM_MODE: ServiceMode = "system"
UNIT_NAME = "audiodoc.service"
SYSTEM_UNIT_DIRECTORY = Path("/etc/systemd/system")
DEFAULT_IP_ADDRESS_ALLOW = ("10.8.0.0/24", "127.0.0.1")
PROTECTED_HOME_ROOTS = (Path("/home"), Path("/root"), Path("/run/user"))
SYSTEM_CACHE_DIRECTORY_NAME = "audiodoc"
SYSTEM_MODEL_CACHE = Path("/var/cache") / SYSTEM_CACHE_DIRECTORY_NAME / "huggingface"
PRIVATE_TEMP_ROOTS = (Path("/tmp"), Path("/var/tmp"))  # noqa: S108  # PrivateTmp mounts

_UNIT_TEMPLATE = """[Unit]
Description={description}
After={after}
Wants=network-online.target

[Service]
{directives}

[Install]
WantedBy={wanted_by}
"""


class PythonRuntime(NamedTuple):
    """The interpreter that runs audiodoc and the trees it loads code from."""

    executable: Path
    prefixes: tuple[Path, ...]


def current_runtime() -> PythonRuntime:
    """Return the interpreter and installation prefixes of this process."""
    if not sys.executable:
        message = "Cannot find the Python interpreter that runs audiodoc."
        raise ValueError(message)
    return PythonRuntime(
        Path(sys.executable), (Path(sys.prefix), Path(sys.base_prefix))
    )


def _reject_line_breaks(value: str) -> None:
    """Reject a value that would end or break the line of its directive."""
    if any(character in value for character in "\x00\r\n"):
        message = "Systemd paths must not contain null bytes or line breaks."
        raise ValueError(message)


def _verbatim_systemd_path(value: str) -> str:
    """Escape a path for a directive that takes its whole value verbatim.

    WorkingDirectory and EnvironmentFile resolve only specifiers, so every other
    character stays as it is. Systemd strips trailing whitespace from a value and
    joins a line that ends with a backslash to the next one, so such a path
    cannot be written.
    """
    _reject_line_breaks(value)
    if value != value.rstrip() or value.endswith("\\"):
        message = "Systemd paths must not end with whitespace or a backslash."
        raise ValueError(message)
    return value.replace("%", "%%")


def _word_systemd_path(value: str) -> str:
    """Escape a path for a directive that splits and unquotes words.

    ReadWritePaths does not C-unescape its words: a backslash keeps the next
    character as it is.
    """
    _reject_line_breaks(value)
    escaped = re.sub(r"""([\\\s"'])""", r"\\\1", value)
    return escaped.replace("%", "%%")


def _cescaped_systemd_path(value: str) -> str:
    """Escape a path for a directive that C-unescapes its words."""
    _reject_line_breaks(value)
    escapes = {"\\": "\\\\", " ": r"\x20", "\t": r"\t", '"': r"\x22", "%": "%%"}
    return "".join(escapes.get(character, character) for character in value)


def _quote_systemd_value(value: str) -> str:
    """Quote a systemd value and escape specifier characters."""
    if any(character in value for character in "\x00\r\n"):
        message = "Systemd values must not contain null bytes or line breaks."
        raise ValueError(message)
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return f'"{escaped}"'


def _escape_bind_path(path: Path) -> str:
    """Escape a path for BindReadOnlyPaths, where a colon separates fields."""
    return _cescaped_systemd_path(str(path)).replace(":", r"\:")


def _paths_under_protected_homes(paths: Sequence[Path]) -> tuple[Path, ...]:
    """Return the outermost paths that ProtectHome would hide from the unit."""
    hidden = sorted(
        {
            path
            for path in paths
            if any(path.is_relative_to(root) for root in PROTECTED_HOME_ROOTS)
        }
    )
    outermost: list[Path] = []
    for path in hidden:
        if not any(path.is_relative_to(parent) for parent in outermost):
            outermost.append(path)
    return tuple(outermost)


def _home_protection(home: Path, runtime: PythonRuntime) -> list[str]:
    """Hide home directories but bind the ones the service needs, read-only."""
    needed = _paths_under_protected_homes((home, *runtime.prefixes))
    if not needed:
        return ["ProtectHome=true"]
    binds = " ".join(_escape_bind_path(path) for path in needed)
    return ["ProtectHome=tmpfs", f"BindReadOnlyPaths={binds}"]


def _writable_paths(home: Path) -> str:
    """Return the ReadWritePaths words for the home temp dir and BACKEND_TEMP_DIR.

    The unit reads BACKEND_TEMP_DIR from the home .env file. PrivateTmp already
    makes /tmp and /var/tmp writable, so a temp dir under them, or under the home
    temp dir, needs no entry of its own.
    """
    default = home / "tmp"
    configured = resolve_temp_dir(
        home, dotenv_values(home / ".env").get("BACKEND_TEMP_DIR") or ""
    )
    covered = any(
        configured.is_relative_to(root) for root in (*PRIVATE_TEMP_ROOTS, default)
    )
    paths = (default,) if covered else (default, configured)
    return " ".join(_word_systemd_path(str(path)) for path in paths)


def _validate_unit_arguments(
    home: Path,
    runtime: PythonRuntime,
    mode: ServiceMode,
    memory_limits: tuple[str, str],
) -> None:
    """Reject relative paths, an unknown mode, or a malformed memory limit."""
    if not home.is_absolute():
        message = "The audiodoc home directory must be an absolute path."
        raise ValueError(message)
    if not runtime.executable.is_absolute():
        message = "The Python interpreter must be an absolute path."
        raise ValueError(message)
    if mode not in {USER_MODE, SYSTEM_MODE}:
        message = f"Unsupported systemd service mode: {mode}"
        raise ValueError(message)
    memory_high, memory_max = memory_limits
    for name, value in (("MemoryHigh", memory_high), ("MemoryMax", memory_max)):
        if not re.fullmatch(r"[1-9][0-9]*[KMGTP]?", value):
            message = f"{name} must be a positive integer with an optional unit."
            raise ValueError(message)


def _validated_ip_addresses(ip_address_allow: Sequence[str]) -> tuple[str, ...]:
    """Return the allowed networks after checking that each one is valid."""
    addresses = tuple(ip_address_allow)
    if not addresses:
        message = "At least one IPAddressAllow entry is required."
        raise ValueError(message)
    for address in addresses:
        try:
            ipaddress.ip_network(address, strict=False)
        except ValueError as error:
            message = f"Invalid IPAddressAllow entry: {address}"
            raise ValueError(message) from error
    return addresses


def render_service_unit(
    home: Path,
    *,
    mode: ServiceMode,
    memory_high: str = "10G",
    memory_max: str = "12G",
    ip_address_allow: Sequence[str] = DEFAULT_IP_ADDRESS_ALLOW,
    runtime: PythonRuntime | None = None,
) -> str:
    """Render a systemd unit without filesystem or system side effects.

    The unit starts audiodoc with the interpreter in ``runtime``, which defaults
    to the interpreter of this process, so it works for any installation layout.
    """
    if runtime is None:
        runtime = current_runtime()
    _validate_unit_arguments(home, runtime, mode, (memory_high, memory_max))

    addresses: tuple[str, ...] = ()
    directives = ["Type=simple"]
    if mode == SYSTEM_MODE:
        addresses = _validated_ip_addresses(ip_address_allow)
        directives.extend(("User=audiodoc", "Group=audiodoc"))

    executable = _quote_systemd_value(str(runtime.executable))
    directives.extend(
        (
            f"WorkingDirectory={_verbatim_systemd_path(str(home))}",
            f"EnvironmentFile={_verbatim_systemd_path(str(home / '.env'))}",
            f"Environment={_quote_systemd_value(f'AUDIODOC_HOME={home}')}",
            "Environment=PYTHONUNBUFFERED=1",
            f"ExecStart={executable} -m audiodoc run",
            "Restart=on-failure",
            "RestartSec=5",
            "UMask=0077",
        )
    )
    if mode == SYSTEM_MODE:
        directives.extend(
            (
                "",
                (
                    "# Tune these values to the actual host; keep headroom for "
                    "llama-server."
                ),
                f"MemoryHigh={memory_high}",
                f"MemoryMax={memory_max}",
                "CPUQuota=600%",
                "TasksMax=256",
                "Nice=10",
                "",
                "# Process and filesystem sandbox.",
                "NoNewPrivileges=true",
                "PrivateTmp=true",
                "ProtectSystem=strict",
                *_home_protection(home, runtime),
                f"ReadWritePaths={_writable_paths(home)}",
                f"CacheDirectory={SYSTEM_CACHE_DIRECTORY_NAME}",
                f"Environment={_quote_systemd_value(f'HF_HOME={SYSTEM_MODEL_CACHE}')}",
                "ProtectKernelTunables=true",
                "ProtectKernelModules=true",
                "ProtectControlGroups=true",
                "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX",
                "RestrictNamespaces=true",
                "LockPersonality=true",
                "SystemCallFilter=@system-service",
                "",
                "# Example private subnet. Replace it if your VPN/network differs.",
                "IPAddressDeny=any",
                f"IPAddressAllow={' '.join(addresses)}",
                "",
                (
                    "# For GPU inference, review PrivateDevices/DeviceAllow with "
                    "your driver docs."
                ),
            )
        )

    return _UNIT_TEMPLATE.format(
        description=(
            "audiodoc (Whisper + Document Engine)"
            if mode == SYSTEM_MODE
            else "audiodoc API service"
        ),
        after=(
            "network-online.target wg-quick@wg0.service"
            if mode == SYSTEM_MODE
            else "network-online.target"
        ),
        directives="\n".join(directives),
        wanted_by="multi-user.target" if mode == SYSTEM_MODE else "default.target",
    )


def _copy_through(source: Path, temporary_path: Path, destination: Path) -> None:
    """Copy a file to a temporary path, then move it over the destination."""
    shutil.copy2(source, temporary_path)
    temporary_path.replace(destination)


def _replace_backup(unit_path: Path, backup_path: Path) -> None:
    """Copy the unit to its backup, replacing an old backup, never its target."""
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{backup_path.name}.", dir=backup_path.parent
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        _copy_through(unit_path, temporary_path, backup_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _publish_unit_file(
    descriptor: int,
    content: str,
    temporary_path: Path,
    paths: tuple[Path, Path],
    *,
    exists: bool,
) -> None:
    """Write the unit to its temporary file and move it into place."""
    unit_path, backup_path = paths
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    temporary_path.chmod(0o644)
    if exists:
        _replace_backup(unit_path, backup_path)
        temporary_path.replace(unit_path)
    else:
        os.link(temporary_path, unit_path)


def install_service_unit(
    home: Path,
    *,
    mode: ServiceMode,
    force: bool = False,
    unit_directory: Path | None = None,
) -> Path:
    """Install a unit without enabling or starting the service."""
    if unit_directory is None:
        unit_directory = (
            SYSTEM_UNIT_DIRECTORY
            if mode == SYSTEM_MODE
            else Path.home() / ".config" / "systemd" / "user"
        )
    unit_path = unit_directory / UNIT_NAME
    backup_path = unit_path.with_name(f"{UNIT_NAME}.bak")
    exists = unit_path.exists() or unit_path.is_symlink()
    if exists and not force:
        message = f"Systemd unit exists: {unit_path}; pass --force to replace it."
        raise FileExistsError(message)
    content = render_service_unit(home, mode=mode)
    unit_directory.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{UNIT_NAME}.", dir=unit_directory
    )
    temporary_path = Path(temporary_name)
    try:
        _publish_unit_file(
            descriptor,
            content,
            temporary_path,
            (unit_path, backup_path),
            exists=exists,
        )
    finally:
        temporary_path.unlink(missing_ok=True)
    return unit_path
