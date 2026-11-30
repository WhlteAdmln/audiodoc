# Copyright (c) 2026 Nikolai Zelensky
"""Regression tests for deployment configuration examples."""

import os
import shutil
import subprocess
from configparser import ConfigParser
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.support.system_commands import install_recording_command, path_with

DEPLOY_DIR = Path(__file__).resolve().parents[3] / "deploy"
UFW_SCRIPT = DEPLOY_DIR / "ufw-rules.sh.example"
UFW_VARIABLES = frozenset(
    {"BOT_VPN_IP", "BOT_WG_PUBLIC_IP", "CLIENT_VPN_IP", "CLIENT_WG_PUBLIC_IP"}
)


class UfwRun(NamedTuple):
    """The finished UFW example and the ufw calls it made."""

    result: subprocess.CompletedProcess[str]
    calls: list[str]


def _run_ufw_example(tmp_path: Path, variables: dict[str, str]) -> UfwRun:
    log_path = tmp_path / "ufw.log"
    log_path.touch()
    install_recording_command(tmp_path / "bin", "ufw", log_path)
    environment = {
        name: value for name, value in os.environ.items() if name not in UFW_VARIABLES
    }
    environment["PATH"] = path_with(tmp_path / "bin")
    environment["ADMIN_SSH_IP"] = "198.51.100.71"
    environment.update(variables)
    shell_path = shutil.which("sh") or "/bin/sh"
    result = subprocess.run(  # noqa: S603 - resolved shell runs the local example.
        [shell_path, str(UFW_SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
        timeout=30,
    )
    calls = log_path.read_text(encoding="utf-8").splitlines()
    return UfwRun(result, calls)


@pytest.mark.parametrize(
    ("filename", "address", "private_key", "public_key", "allowed_ips", "endpoint"),
    [
        pytest.param(
            "wireguard-backend.conf.example",
            "10.8.0.1/24",
            "<PRIVATE_KEY_OF_MACHINE_B>",
            "<PUBLIC_KEY_OF_MACHINE_A>",
            "10.8.0.2/32",
            None,
            id="backend",
        ),
        pytest.param(
            "wireguard-client.conf.example",
            "10.8.0.2/24",
            "<PRIVATE_KEY_OF_MACHINE_A>",
            "<PUBLIC_KEY_OF_MACHINE_B>",
            "10.8.0.1/32",
            "<PUBLIC_ENDPOINT_OF_MACHINE_B>:51820",
            id="client",
        ),
    ],
)
def test_wireguard_examples_use_placeholders_and_expected_addresses(
    filename: str,
    address: str,
    private_key: str,
    public_key: str,
    allowed_ips: str,
    endpoint: str | None,
) -> None:
    parser = ConfigParser(interpolation=None, strict=True)
    with (DEPLOY_DIR / filename).open(encoding="utf-8") as config_file:
        parser.read_file(config_file)
    interface = parser["Interface"]
    peer = parser["Peer"]

    actual = (
        parser.sections(),
        interface.get("address"),
        interface.get("privatekey"),
        peer.get("publickey"),
        peer.get("allowedips"),
        peer.get("endpoint"),
    )
    expected = (
        ["Interface", "Peer"],
        address,
        private_key,
        public_key,
        allowed_ips,
        endpoint,
    )
    assert actual == expected, "the WireGuard example has wrong values"


@pytest.fixture(name="ci_workflow")
def fixture_ci_workflow() -> str:
    """Return the text of the CI workflow."""
    return (DEPLOY_DIR.parent / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    "expected_line",
    [
        "from audiodoc.service import render_service_unit",
        'systemd-analyze verify "${service_file}"',
    ],
)
def test_ci_systemd_verification_uses_canonical_renderer(
    ci_workflow: str, expected_line: str
) -> None:
    assert expected_line in ci_workflow, "CI must verify the rendered service unit"


def test_ci_systemd_verification_does_not_copy_the_example_unit(
    ci_workflow: str,
) -> None:
    example_redirect = 'deploy/audiodoc.service.example > "${service_file}"'
    assert example_redirect not in ci_workflow, "CI must not verify the example unit"


@pytest.mark.parametrize(
    ("variables", "address", "rule"),
    [
        pytest.param(
            {}, "10.8.0.2", "8000 proto tcp comment Client to audiodoc", id="default"
        ),
        pytest.param(
            {"CLIENT_VPN_IP": "10.44.7.3"},
            "10.44.7.3",
            "8000 proto tcp comment Client to audiodoc",
            id="client",
        ),
        pytest.param(
            {"BOT_VPN_IP": "10.61.2.9"},
            "10.61.2.9",
            "8080 proto tcp comment Client to LLM",
            id="deprecated",
        ),
        pytest.param(
            {"CLIENT_VPN_IP": "10.17.5.40", "BOT_VPN_IP": "10.23.0.8"},
            "10.17.5.40",
            "8080 proto tcp comment Client to LLM",
            id="client-wins",
        ),
        pytest.param(
            {"CLIENT_WG_PUBLIC_IP": "203.0.113.58"},
            "203.0.113.58",
            "51820 proto udp comment WireGuard peer A",
            id="wireguard-client",
        ),
        pytest.param(
            {"BOT_WG_PUBLIC_IP": "192.0.2.144"},
            "192.0.2.144",
            "51820 proto udp comment WireGuard peer A",
            id="wireguard-deprecated",
        ),
    ],
)
def test_ufw_example_allows_the_client_address(
    tmp_path: Path, variables: dict[str, str], address: str, rule: str
) -> None:
    expected_call = f"allow from {address} to any port {rule}"

    run = _run_ufw_example(tmp_path, variables)

    assert expected_call in run.calls, "the UFW example must allow the client address"


@pytest.mark.parametrize(
    ("variables", "expected_warning"),
    [
        pytest.param(
            {"BOT_VPN_IP": "10.36.1.12"},
            "BOT_VPN_IP is deprecated; set CLIENT_VPN_IP instead",
            id="vpn",
        ),
        pytest.param(
            {"BOT_WG_PUBLIC_IP": "198.51.100.203"},
            "BOT_WG_PUBLIC_IP is deprecated; set CLIENT_WG_PUBLIC_IP instead",
            id="wireguard",
        ),
    ],
)
def test_ufw_example_warns_about_a_deprecated_variable(
    tmp_path: Path, variables: dict[str, str], expected_warning: str
) -> None:
    run = _run_ufw_example(tmp_path, variables)

    assert expected_warning in run.result.stderr, "a deprecated name must warn"


def test_ufw_example_rejects_a_client_address_that_is_not_ipv4(
    tmp_path: Path,
) -> None:
    variables = {"CLIENT_VPN_IP": "fd00:8::5"}

    run = _run_ufw_example(tmp_path, variables)

    actual = (run.result.returncode, run.calls)
    expected_rejection: tuple[int, list[str]] = (2, [])
    assert actual == expected_rejection, (
        "a non-IPv4 client address must stop the script"
    )
