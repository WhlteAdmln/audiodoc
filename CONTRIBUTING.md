# Contributing

1. Use Python 3.13 and GNU Make. `make venv` creates `.venv` with `python3.13` and refuses any other version; set `PYTHON_BOOTSTRAP` to the path of another Python 3.13 interpreter. The package itself supports Python 3.11.5 or newer.
2. Create a focused branch for your change.
3. Create a virtual environment with `make venv`.
4. Install development dependencies with `make install-dev`.
5. Keep changes focused and preserve existing application behavior unless the task requires otherwise.
6. Add or update tests for changed behavior. Tests must not require network access, a GPU, or real secrets.
7. Run `make fix` to apply Ruff fixes and formatting.
8. Run `make check` before opening a pull request.
9. For integration tests, install Tesseract OCR (Russian and English) and DjVuLibre, then run `make test-integration`.
10. LLM agents must also follow the rules in [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md). Planned work is tracked in GitHub issues; one issue is one session and one pull request.
11. Follow the [development principles](docs/development-principles.md): they explain the reasons behind these rules.
12. Open a pull request describing the change and the checks you ran. Do not include secrets, local environments, or generated build artifacts.

## Checks and CI

`make check` runs every CI gate that needs only Python and network access: lint and documentation checks, mypy, pylint, deptry, vulture, import contracts, `pip check`, unit tests with coverage that fail when a test is skipped (`make test-no-skips`), the unit tests of each engine alone (`make test-transcription-engine` and `make test-document-engine`), `pip-audit` of the lock (`make audit`) and a release build with verified checksums (`make release-check`). The test dependencies are the `test` extra of `pyproject.toml`; the `dev` extra includes it.

`make test-transcription-engine` and `make test-document-engine` run the unit tests of one engine (`tests/unit/transcription_engine/` or `tests/unit/document_engine/`) alone, without a coverage threshold. Those tests import only the support modules of the kernel (`tests/support/core/`) and of their own engine (`tests/support/transcription_engine/` or `tests/support/document_engine/`); the support modules of the application stay in `tests/support/`. CI runs both targets on Python 3.12.

`make build` builds the release assets in `dist/` (source distribution, wheel, `constraints.txt` and `SHA256SUMS`) with `scripts/build_release.sh`. It always builds the version of `pyproject.toml`; `VERSION` only names the root folder that the script expects in the source distribution, so `make build VERSION=<version>` with any other version fails with `Source distribution is missing .env.example`. Like `make release-check`, it puts the scripts directory of the project interpreter (`.venv` when it exists) first on `PATH`, so the script runs the `build` module of the project environment, not that of the system `python3`.

`make lint` also runs `scripts/check_test_layout.py` and `scripts/check_test_rules.py`. The second one fails when a `test_*.py` or `conftest.py` module under `tests/` uses mocks (`unittest.mock`, `mock`, the `mocker` fixture or `assert_called*`), defines a class inside a function, imports `tempfile` or `time.sleep`, when a test function calls `time.sleep`, when a comment inside a test function is not a `# noqa`, `# pylint:`, `# type:` or `# pragma:` pragma followed by a reason, or when a test function has a docstring. It also fails when a test does not have exactly one assert or an assert has no failure message.

Only CI runs the jobs that need system tools or services: integration tests with Tesseract and DjVuLibre (`make test-integration-no-skips`), the real Whisper test (`make test-e2e-no-skips`), the Docker image (`make docker`), the start of the installed wheel, the installer smoke test against a locally served release, and the systemd, UFW and nginx examples. Like `make test-no-skips`, both test targets fail when a test is skipped.

After the `build` job builds the release assets, it installs the dependencies from `dist/constraints.txt` with `--require-hashes` and the wheel with `--no-deps` into a virtual environment outside the checkout, creates a `.env` with `audiodoc init --model tiny` in a throwaway home, starts `audiodoc run` from a temporary directory with the tiny model from the Whisper cache and fails unless `/health` and `/ready` answer `200` within three minutes; on failure it prints the service log, and it always stops the service.

The manual release workflow `release.yml` first calls the whole `ci.yml` as a reusable workflow, so the released commit passes every CI job, including the real Whisper test, before the release assets are built; the Docker image of `main` (tags `latest` and the commit SHA) is pushed only on a push to `main`. A release run that is not a dry run pushes the versioned image `ghcr.io/<owner>/audiodoc:<version>`; a dry run pushes no image. No `cuda` image is published: `docker compose -f compose.yaml -f compose.cuda.yaml up --build` builds it locally, and `AUDIODOC_CUDA_IMAGE` sets its tag.

These jobs install their system packages with the shared step `.github/actions/apt-install`, which takes the name of a package list in `.github/apt-packages/`. The `apt-cache.yml` workflow runs nightly and on demand, downloads the `.deb` files of every list and saves them with `actions/cache` under a key made of the runner image family (`ImageOS`), a hash of the package lists and the date. The install step restores the newest cache with a matching prefix, copies its `.deb` files into the apt archive directory, then runs `apt-get update` and `apt-get install` of the list, so apt reuses the cached files whose versions match and downloads only the rest; when no cache matches, the list is installed from the network. A cache saved on `main` is also restored by pull request runs.

On a pull request the `pr-size` CI job runs `scripts/report_pr_size.py --base HEAD^1` and prints the number of changed lines (insertions plus deletions) next to the 256-line limit of [the development principles](docs/development-principles.md). `requirements-lock.txt`, `*.ru.md` translations and files marked `linguist-generated` in `.gitattributes` are not counted. The job only reports and never fails.

SonarQube Cloud analyzes every pull request with automatic analysis and its GitHub App posts the quality gate result in the pull request; `.sonarcloud.properties` sets the analyzed sources (`audiodoc`, `scripts`), the tests (`tests`) and the Python versions. The quality profiles have every rule active, and the quality gate fails on any new issue, on an unreviewed security hotspot, on a rating worse than A and on any new duplicated line. Automatic analysis does not import coverage reports, so coverage stays enforced by pytest.

## Documentation checks

`make docs-check` runs `scripts/check_docs.py`. It runs the changelog check and the modules of `scripts/docs_checks/`: `links.py` (local links and their anchors), `russian.py` (H2 section parity and Cyrillic text of `.ru.md` twins), `settings.py` (settings against `.env.example` and `docs/configuration.md`), `cli_commands.py` (documented CLI commands against the real parser), `code_paths.py` (paths under `audiodoc/`, `scripts/` and `tests/` named in the inline code of `README*.md`, `CONTRIBUTING*.md` and `docs/` exist), one project-specific check, and `markdown.py` (helpers the others share). Each module has its tests in `tests/unit/scripts/docs_checks/`.

`markdown.py`, `links.py`, `russian.py` and `code_paths.py` are the same in audiodoc and bot-obormot; `code_paths.py` takes the package directory from `project.name` in `pyproject.toml`. The other modules differ on purpose:

- Settings source: audiodoc reads `audiodoc.config.Settings` and maps the field `TEMP_DIR` to the variable `BACKEND_TEMP_DIR`; bot-obormot reads `bot_obormot.settings.Settings` and skips the computed fields `DEFAULT_HISTORY_EXCHANGES` and `DEFAULT_SYSTEM_PROMPT`. Each lists its own names that are documented but are not settings (`AUDIODOC_HOME`, `AUDIODOC_HOST`, `AUDIODOC_PORT` in audiodoc, `BOT_OBORMOT_HOME` in bot-obormot).
- Project-specific check: audiodoc checks that every path of `contract/openapi.json` appears in `docs/api.md` (`openapi.py`); bot-obormot checks that every Telegram command declared as `Command("...")` in `bot_obormot/` appears in `docs/commands.md` (`telegram_commands.py`).
- CLI command check: only the command name (`audiodoc` or `bot-obormot`) and the parser it imports (`audiodoc.cli` or `bot_obormot.cli`) differ.

## Changelog

Every `CHANGELOG.md` entry is one short sentence that starts with a link to the issue it closes, for example `- [#107](https://github.com/WhlteAdmln/audiodoc/issues/107) audiodoc doctor no longer reports ...`. The details stay in the issue.

## Dependency updates

Renovate is the only tool that updates dependencies, opens pull requests and merges them; its configuration is `.github/renovate.json5`. Minor and patch updates are merged automatically after every check passes, except for the parsers and network libraries listed in the configuration, which are merged automatically only for patches. A human merges every update that can run code with more trust than the application: major updates, `0.x` releases, GitHub Actions, pre-commit hooks and the build tooling (`setuptools`, `wheel`, `build`, `packaging`). Python versions and the image base are changed by hand. The Docker base images in `Dockerfile`, `compose.yaml`, `compose.cuda.yaml` and `.github/workflows/ci.yml` are pinned as `<image>:<tag>@sha256:<digest>`; Renovate updates `Dockerfile` with its `dockerfile` manager and the upper-case build arguments of the Compose files and the images in the `run` steps of the workflows with a `custom.regex` manager, whose tag updates a human merges. The lock is refreshed on the first day of each month in `renovate/pip-compile-refresh`; it is the only way transitive packages change, and a human merges it. `requirements-lock.txt` is generated by `make lock`, which runs the `uv` that `make install-dev` installs from the `dev` extra, and is never edited by hand; the same command writes `requirements-release.txt`, the same pins with SHA-256 hashes that the Docker image and the installer install with `--require-hashes` and that the release ships as `constraints.txt`, and `requirements-build.txt`, the hashed pins of `build` from `requirements-build.in` that CI and the release workflow install. `scripts/check_lock.py` fails when the two runtime locks differ or a hashed lock entry has no hash. Renovate regenerates the locks with the same command, and `make lock` skips releases younger than 14 days (`make lock LOCK_MIN_RELEASE_AGE_DAYS=0` turns the cutoff off when `pyproject.toml` already requires a newer release). A release must be 14 days old before it is proposed; security fixes are not delayed.

Dependabot alerts and the dependency graph stay enabled as a second source of vulnerability reports, and Renovate reads the alerts. Dependabot security updates and version updates are disabled so that only one tool opens pull requests.

## Code style

Use the assignment expression `:=` only when the value is needed for the condition and is used again inside the block, as in `while chunk := file.read(size):`. Use a plain assignment when the name is used once, when the expression becomes nested or hard to read, or when two separate lines show the order of steps better. The goal is to avoid computing the same value twice, not to save lines.

## Open questions

- Abandoned dependencies reported by Renovate (for example `odfpy`, `defusedxml`, `pytesseract`, `python-pptx`): review whether to replace them. Several of them parse untrusted files.
- `max-try-statements = 1` in the pylint configuration is reported for existing long `try` blocks; they are split gradually.
