# Copyright (c) 2026 Nikolai Zelensky
"""Regression tests for release asset generation and workflow configuration."""

from pathlib import Path

import pytest

from scripts.release_notes import extract_release_notes

ROOT_DIR = Path(__file__).resolve().parents[3]


def _read_project_file(*parts: str) -> str:
    return ROOT_DIR.joinpath(*parts).read_text(encoding="utf-8")


def _release_entry(changelog: str, version: str) -> str:
    return changelog.split(f"## [{version}] - ", maxsplit=1)[1].split(
        "\n## [", maxsplit=1
    )[0]


def test_extract_release_notes_selects_only_the_requested_version() -> None:
    changelog = (
        "# Changelog\n\n"
        "## [Unreleased]\n\n"
        "Unreleased changes.\n\n"
        "## [1.2.3] - 2026-11-06\n\n"
        "### Added\n\n"
        "- Release feature.\n\n"
        "## [1.2.2] - 2026-10-01\n\n"
        "Previous release.\n"
    )

    expected_extract_release_notes = "### Added\n\n- Release feature.\n"
    assert (
        extract_release_notes(changelog, "1.2.3") == expected_extract_release_notes
    ), "release notes must contain only the requested version entry"


def test_extract_release_notes_rejects_a_missing_version() -> None:
    changelog = "# Changelog\n\n## [Unreleased]\n"
    expected_message = "Missing release entry."

    with pytest.raises(ValueError, match="Missing release entry") as error:
        extract_release_notes(changelog, "1.0.0")

    assert str(error.value) == expected_message, "a missing version must be reported"


def test_extract_release_notes_rejects_an_empty_version_entry() -> None:
    changelog = "## [1.0.0] - 2026-11-06\n\n## [0.9.0] - 2026-10-01\n"
    expected_message = "Empty release entry."

    with pytest.raises(ValueError, match="Empty release entry") as error:
        extract_release_notes(changelog, "1.0.0")

    assert str(error.value) == expected_message, "an empty entry must be reported"


@pytest.mark.parametrize(
    "fragment",
    [
        "needs: ci",
        "uses: ./.github/workflows/ci.yml",
        "dry_run:",
        "default: true",
        'GITHUB_REF" != "refs/heads/main"',
        "project_version",
        "git ls-remote",
        "python scripts/release_notes.py",
        "actions/upload-artifact@",
        "name: release-assets-${{ inputs.version }}",
        "actions/attest@",
        "dist/build-provenance.sigstore.json",
    ],
)
def test_release_workflow_requires_full_ci_and_defaults_to_dry_run(
    fragment: str,
) -> None:
    workflow = _read_project_file(".github", "workflows", "release.yml")
    assert fragment in workflow, f"release.yml must contain {fragment!r}"


@pytest.mark.parametrize(
    "fragment",
    [
        "if: inputs.dry_run == false",
        'gh release create "$tag" dist/*',
        '--notes-file "$RUNNER_TEMP/release-notes.md"',
        "--draft",
        'docker push "${image}:${RELEASE_VERSION}"',
    ],
)
def test_non_dry_release_creates_a_draft_and_publishes_versioned_image(
    fragment: str,
) -> None:
    workflow = _read_project_file(".github", "workflows", "release.yml")
    assert fragment in workflow, f"release.yml must contain {fragment!r}"


def test_non_dry_release_uses_the_changelog_instead_of_generated_notes() -> None:
    workflow = _read_project_file(".github", "workflows", "release.yml")
    generated_notes_option = "--generate-notes"
    assert generated_notes_option not in workflow, "release notes must not be generated"


@pytest.mark.parametrize(
    "fragment",
    [
        "python3 -m build --sdist --wheel --outdir dist .",
        'sdists=("dist/${DIST_NAME}"-*.tar.gz)',
        'wheels=("dist/${DIST_NAME}"-*.whl)',
        'tar -tzf "${sdists[0]}"',
        '"${SDIST_ROOT}/.env.example"',
        '"${SDIST_ROOT}/.env"',
        'sha256sum "${sdists[0]##*/}" "${wheels[0]##*/}" constraints.txt > SHA256SUMS',
        "cp requirements-release.txt dist/constraints.txt",
    ],
)
def test_release_build_produces_sdist_wheel_and_checksums(fragment: str) -> None:
    script = _read_project_file("scripts", "build_release.sh")
    assert fragment in script, f"build_release.sh must contain {fragment!r}"


@pytest.mark.parametrize("workflow_name", ["ci.yml", "release.yml"])
def test_workflow_installs_the_build_frontend_from_the_hashed_lock(
    workflow_name: str,
) -> None:
    workflow = _read_project_file(".github", "workflows", workflow_name)
    unpinned_installs = workflow.count('"build>=')
    hashed_installs = workflow.count("--require-hashes -r requirements-build.txt")
    assert (unpinned_installs, hashed_installs > 0) == (0, True), (
        f"{workflow_name} installs build outside the hashed lock"
    )


def test_ci_installs_the_wheel_dependencies_by_hash() -> None:
    workflow = _read_project_file(".github", "workflows", "ci.yml")
    hashed_install = '--require-hashes -r "$constraints"'
    assert hashed_install in workflow, "CI installs the wheel without hash checks"


def test_release_build_does_not_use_git_archive() -> None:
    script = _read_project_file("scripts", "build_release.sh")
    git_archive = "git archive"
    assert git_archive not in script, "build_release.sh must not use git archive"


@pytest.mark.parametrize(
    "fragment",
    [
        "Build source distribution, wheel and checksums",
        "sdists=(dist/audiodoc-*.tar.gz)",
        "wheels=(dist/audiodoc-*.whl)",
        "sha256sum --check --status SHA256SUMS",
    ],
)
def test_ci_build_job_verifies_both_release_distribution_formats(fragment: str) -> None:
    workflow = _read_project_file(".github", "workflows", "ci.yml")
    assert fragment in workflow, f"ci.yml must contain {fragment!r}"


@pytest.mark.parametrize(
    "request_command",
    [
        'curl --fail --silent --show-error "${base_url}/health"',
        'curl --fail --silent --show-error "${base_url}/ready"',
    ],
)
def test_ci_build_job_requests_the_endpoint_of_the_installed_wheel(
    request_command: str,
) -> None:
    workflow = _read_project_file(".github", "workflows", "ci.yml")
    assert request_command in workflow, f"ci.yml must run {request_command!r}"


def test_ci_lint_job_runs_every_static_analysis_gate() -> None:
    workflow = (ROOT_DIR / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )

    lint_command = "run: make types pylint deptry vulture import-lint"
    assert lint_command in workflow, "the lint job must run every static gate"


@pytest.mark.parametrize(
    "job",
    ["lint", "test", "integration", "e2e", "audit", "build", "docker", "installer"],
)
def test_ci_defines_the_required_job(job: str) -> None:
    workflow = (ROOT_DIR / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    assert f"\n  {job}:\n" in workflow, f"ci.yml must define the {job} job"


@pytest.mark.parametrize(
    "command",
    [
        "run: make lint",
        "run: make test-no-skips",
        "run: make test-integration-no-skips",
        "run: make test-e2e-no-skips",
        "run: make audit",
        "run: make build VERSION=",
        "run: make docker",
        "run: make installer",
    ],
)
def test_ci_runs_the_required_make_command(command: str) -> None:
    workflow = (ROOT_DIR / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    assert command in workflow, f"ci.yml must run {command!r}"


def test_ci_installs_the_test_dependencies_only_from_the_lock() -> None:
    workflow = _read_project_file(".github", "workflows", "ci.yml")
    unlocked_install = 'python -m pip install ".[test]"'
    assert unlocked_install not in workflow, "ci.yml must not test unlocked versions"


def test_ci_docker_job_waits_for_the_healthy_service() -> None:
    workflow = (ROOT_DIR / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )

    start_command = "up --detach --wait --wait-timeout 180 audiodoc"
    assert start_command in workflow, "the docker job must wait for the health check"


@pytest.mark.parametrize(
    ("target", "call"),
    [
        ("test-no-skips", "$(call run_without_skips,test,Unit)"),
        (
            "test-integration-no-skips",
            "$(call run_without_skips,test-integration,Integration)",
        ),
        ("test-e2e-no-skips", "$(call run_without_skips,test-e2e,E2E)"),
    ],
)
def test_no_skips_target_fails_on_skipped_tests(target: str, call: str) -> None:
    makefile = (ROOT_DIR / "Makefile").read_text(encoding="utf-8")
    assert f"{target}:\n\t{call}\n" in makefile, f"{target} must reject skips"


def test_ci_runs_the_e2e_job_for_a_manual_run() -> None:
    workflow = _read_project_file(".github", "workflows", "ci.yml")
    e2e_condition = (
        "if: github.event_name == 'schedule'"
        " || github.event_name == 'workflow_dispatch'"
    )
    assert e2e_condition in workflow, "a release run must run the e2e job"


def test_ci_e2e_cache_key_follows_the_pinned_model_revisions() -> None:
    workflow = _read_project_file(".github", "workflows", "ci.yml")
    cache = (
        "          path: .cache/huggingface/hub\n"
        "          key: ${{ runner.os }}-whisper-tiny-${{ hashFiles("
        "'requirements-lock.txt', "
        "'audiodoc/transcription_engine/model_revisions.py') }}\n"
    )
    assert cache in workflow, "the e2e Whisper cache key ignores the pinned revisions"


def test_ci_build_cache_key_follows_the_pinned_model_revisions() -> None:
    workflow = _read_project_file(".github", "workflows", "ci.yml")
    cache = (
        "          (cd dist && sha256sum --check --status SHA256SUMS)\n"
        "      - name: Cache Whisper tiny model\n"
        "        id: whisper-cache\n"
        "        uses: actions/cache@55cc8345863c7cc4c66a329aec7e433d2d1c52a9"
        " # v6.1.0\n"
        "        with:\n"
        "          path: .cache/whisper\n"
        "          key: ${{ runner.os }}-whisper-tiny-${{ hashFiles("
        "'requirements-lock.txt', "
        "'audiodoc/transcription_engine/model_revisions.py') }}\n"
    )
    assert cache in workflow, "the build Whisper cache key ignores the pinned revisions"


def test_ci_pushes_the_docker_image_only_on_a_push_to_main() -> None:
    workflow = _read_project_file(".github", "workflows", "ci.yml")
    publish_job = (
        "  docker-publish:\n"
        "    name: Publish Docker image\n"
        "    needs: docker\n"
        "    if: github.event_name == 'push' && github.ref == 'refs/heads/main'\n"
    )
    assert publish_job in workflow, "a release run must not push the image"


def test_check_target_runs_every_local_ci_gate() -> None:
    makefile = (ROOT_DIR / "Makefile").read_text(encoding="utf-8")
    joined = makefile.replace("\\\n", " ")
    check_line = next(line for line in joined.splitlines() if line.startswith("check:"))
    gates = check_line.removeprefix("check:").split()
    expected_gates = [
        "lint",
        "types",
        "pylint",
        "deptry",
        "vulture",
        "import-lint",
        "pip-check",
        "test-no-skips",
        "test-transcription-engine",
        "test-document-engine",
        "audit",
        "release-check",
        "docs-check",
    ]
    assert gates == expected_gates, "make check must run every local CI gate"


def test_docs_check_runs_script_and_pre_commit() -> None:
    makefile = (ROOT_DIR / "Makefile").read_text(encoding="utf-8")
    docs_check = (
        "docs-check:\n"
        "\t$(PYTHON) -m scripts.check_docs\n"
        "\t$(PYTHON) -m pre_commit run --all-files"
    )
    assert docs_check in makefile, "docs-check must run the script and pre-commit"


@pytest.mark.parametrize(
    "fix_command",
    ["$(PYTHON) -m ruff check . --fix", "$(PYTHON) -m ruff format ."],
)
def test_fix_target_runs_ruff(fix_command: str) -> None:
    makefile = (ROOT_DIR / "Makefile").read_text(encoding="utf-8")
    assert fix_command in makefile, "make fix must run the ruff command"


@pytest.mark.parametrize(
    "command",
    [
        "$(PYTHON_SCRIPTS_DIR)/shfmt -i 0 -d install.sh",
        "$(PYTHON_SCRIPTS_DIR)/shellcheck $(shell git ls-files '*.sh' '*.sh.example')",
        (
            "find scripts -type f -name '*.sh' -exec "
            "$(PYTHON_SCRIPTS_DIR)/shfmt -i 2 -sr -d {} +"
        ),
        (
            "find deploy -type f -name '*.sh' -exec "
            "$(PYTHON_SCRIPTS_DIR)/shfmt -i 2 -sr -d {} +"
        ),
        (
            "find deploy -type f -name '*.sh.example' -exec "
            "$(PYTHON_SCRIPTS_DIR)/shfmt -i 2 -sr -d {} +"
        ),
    ],
)
def test_lint_runs_tools_from_project_environment(command: str) -> None:
    makefile = _read_project_file("Makefile")
    assert command in makefile, f"make lint must run {command!r}"


@pytest.mark.parametrize(
    "fragment",
    [
        "language: system",
        "entry: shfmt",
        "entry: ruff",
        "entry: shellcheck",
        "shellcheck-py",
    ],
)
def test_pre_commit_does_not_run_tools_from_the_system(fragment: str) -> None:
    pre_commit_config = _read_project_file(".pre-commit-config.yaml")
    assert fragment not in pre_commit_config, (
        f".pre-commit-config.yaml must not contain {fragment!r}"
    )


def test_pyproject_pins_the_shellcheck_package() -> None:
    pyproject = _read_project_file("pyproject.toml")
    shellcheck_pin = '"shellcheck-py==0.11.0.1"'
    assert shellcheck_pin in pyproject, "pyproject.toml must pin shellcheck-py"


@pytest.mark.parametrize(
    "fragment",
    [
        "PYTHON_VERSION ?= 3.13",
        "PYTHON_BOOTSTRAP ?= python$(PYTHON_VERSION)",
        "PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)",
        'expected="$(PYTHON_VERSION)"',
        'command -v "$(PYTHON_BOOTSTRAP)"',
        ".venv/bin/python -c",
        "rm -rf .venv",
        '"$(PYTHON_BOOTSTRAP)" -m venv .venv',
    ],
)
def test_venv_requires_configured_python_version(fragment: str) -> None:
    makefile = _read_project_file("Makefile")
    assert fragment in makefile, f"Makefile must contain {fragment!r}"


def test_build_defaults_to_the_project_version() -> None:
    makefile = _read_project_file("Makefile")
    fragment = "VERSION ?= $(PROJECT_VERSION)"
    assert fragment in makefile, "make build must not default to a foreign version"


def test_build_runs_the_release_script_from_the_project_environment() -> None:
    makefile = _read_project_file("Makefile")
    fragment = (
        'build:\n\tPATH="$(PYTHON_SCRIPTS_DIR):$$PATH" '
        'bash scripts/build_release.sh "$(VERSION)"'
    )
    assert fragment in makefile, "make build must not use the system build module"


def test_sdist_manifest_includes_only_the_safe_environment_template() -> None:
    manifest = _read_project_file("MANIFEST.in").splitlines()
    expected_manifest = ["include .env.example", "exclude .env"]
    assert manifest == expected_manifest, "MANIFEST.in must ship only .env.example"


def test_declares_project_version_040() -> None:
    pyproject = _read_project_file("pyproject.toml")
    version_line = 'version = "0.4.0"'
    assert version_line in pyproject, "pyproject.toml must declare version 0.4.0"


@pytest.mark.parametrize(
    "fragment",
    [
        "### Added",
        "### Changed",
        "### Removed",
        "Deprecated functionality is not supported starting with 0.3.0.",
    ],
)
def test_changelog_release_030_entry_lists_the_changes(fragment: str) -> None:
    release_entry = _release_entry(_read_project_file("CHANGELOG.md"), "0.3.0")
    assert fragment in release_entry, f"the 0.3.0 entry must contain {fragment!r}"


@pytest.mark.parametrize(
    "section", ["### Added", "### Changed", "### Deprecated", "### Removed"]
)
def test_changelog_keeps_the_release_020_entry(section: str) -> None:
    changelog = _read_project_file("CHANGELOG.md")
    release_entry = changelog.split("## [0.2.0] - ", maxsplit=1)[1]
    assert section in release_entry, f"the 0.2.0 entry must contain {section!r}"
