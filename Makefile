PYTHON_VERSION ?= 3.13
PYTHON_BOOTSTRAP ?= python$(PYTHON_VERSION)
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
VERSION ?= $(PROJECT_VERSION)
PROJECT_VERSION = $(shell $(PYTHON) -c "import tomllib; from pathlib import Path; print(tomllib.loads(Path('pyproject.toml').read_text(encoding='utf-8'))['project']['version'])")
PYTHON_SCRIPTS_DIR = $(shell $(PYTHON) -c "import sysconfig; print(sysconfig.get_path('scripts'))")

# soupsieve 4.x, the fix for GHSA-mmhr-3c5m-f64f, requires Python 3.11.5 or newer.
LOCK_PYTHON_VERSION ?= 3.11.5
# Releases younger than this are skipped; 0 turns the cutoff off.
LOCK_MIN_RELEASE_AGE_DAYS ?= 14

.PHONY: venv install-dev lint fix types pylint deptry vulture import-lint test \
        test-integration test-e2e integration e2e audit build docker installer \
        cov docs-check lock contract check clean pip-check test-no-skips \
        test-integration-no-skips test-e2e-no-skips release-check \
        test-transcription-engine test-document-engine

venv:
	@set -eu; \
	expected="$(PYTHON_VERSION)"; \
	if [ -x .venv/bin/python ] && .venv/bin/python -c \
		'import sys; raise SystemExit(".".join(map(str, sys.version_info[:2])) != sys.argv[1])' \
		"$$expected"; then \
		echo "Virtual environment already uses Python $$expected"; \
		exit 0; \
	fi; \
	if ! command -v "$(PYTHON_BOOTSTRAP)" >/dev/null 2>&1; then \
		echo "Python $$expected is required. Install it or set PYTHON_BOOTSTRAP." >&2; \
		exit 1; \
	fi; \
	if ! "$(PYTHON_BOOTSTRAP)" -c \
		'import sys; raise SystemExit(".".join(map(str, sys.version_info[:2])) != sys.argv[1])' \
		"$$expected"; then \
		echo "PYTHON_BOOTSTRAP must point to Python $$expected." >&2; \
		exit 1; \
	fi; \
	rm -rf .venv; \
	"$(PYTHON_BOOTSTRAP)" -m venv .venv

install-dev: venv
	.venv/bin/python -m pip install -r requirements-dev.txt

lint: docs-check
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .
	$(PYTHON) scripts/check_lock.py
	$(PYTHON) scripts/check_test_layout.py
	$(PYTHON) scripts/check_test_rules.py
	$(PYTHON_SCRIPTS_DIR)/shfmt -i 0 -d install.sh
	find scripts -type f -name '*.sh' -exec $(PYTHON_SCRIPTS_DIR)/shfmt -i 2 -sr -d {} +
	find deploy -type f -name '*.sh' -exec $(PYTHON_SCRIPTS_DIR)/shfmt -i 2 -sr -d {} +
	find deploy -type f -name '*.sh.example' -exec $(PYTHON_SCRIPTS_DIR)/shfmt -i 2 -sr -d {} +
	$(PYTHON_SCRIPTS_DIR)/shellcheck $(shell git ls-files '*.sh' '*.sh.example')

fix:
	$(PYTHON) -m ruff check . --fix
	$(PYTHON) -m ruff format .

types:
	$(PYTHON) -m mypy audiodoc

pylint:
	$(PYTHON) -m pylint audiodoc scripts tests

deptry:
	$(PYTHON_SCRIPTS_DIR)/deptry .

vulture:
	$(PYTHON_SCRIPTS_DIR)/vulture

import-lint:
	$(PYTHON_SCRIPTS_DIR)/lint-imports

test:
	$(PYTHON) -m pytest -q -rs -m "not integration and not e2e" \
		--cov=audiodoc --cov-branch \
		--cov-report=term-missing:skip-covered \
		--cov-report=xml --cov-report=html --junitxml=junit.xml

test-transcription-engine:
	$(PYTHON) -m pytest -q -rs tests/unit/transcription_engine

test-document-engine:
	$(PYTHON) -m pytest -q -rs tests/unit/document_engine

test-integration:
	$(PYTHON) -m pytest -q -rs -m integration

test-e2e:
	$(PYTHON) -c "from faster_whisper.utils import download_model; from audiodoc.transcription_engine.model_revisions import MODEL_REVISIONS; download_model('tiny', revision=MODEL_REVISIONS['tiny'])"
	$(PYTHON) -m pytest -q -rs -m e2e

integration: test-integration

e2e: test-e2e

lock:
	set -e; \
	cutoff=""; \
	if [ "$(LOCK_MIN_RELEASE_AGE_DAYS)" -gt 0 ]; then \
		cutoff="$$($(PYTHON) -c "from datetime import datetime, timedelta, timezone; print((datetime.now(timezone.utc) - timedelta(days=$(LOCK_MIN_RELEASE_AGE_DAYS))).strftime('%Y-%m-%dT%H:%M:%SZ'))")"; \
	fi; \
	env $${cutoff:+UV_EXCLUDE_NEWER=$$cutoff} \
		$(PYTHON_SCRIPTS_DIR)/uv pip compile pyproject.toml --python-version=$(LOCK_PYTHON_VERSION) \
		--output-file=requirements-lock.txt; \
	env $${cutoff:+UV_EXCLUDE_NEWER=$$cutoff} \
		$(PYTHON_SCRIPTS_DIR)/uv pip compile pyproject.toml --python-version=$(LOCK_PYTHON_VERSION) \
		--constraint=requirements-lock.txt --generate-hashes \
		--output-file=requirements-release.txt; \
	env $${cutoff:+UV_EXCLUDE_NEWER=$$cutoff} \
		$(PYTHON_SCRIPTS_DIR)/uv pip compile requirements-build.in --python-version=$(LOCK_PYTHON_VERSION) \
		--generate-hashes --output-file=requirements-build.txt

audit:
	$(PYTHON_SCRIPTS_DIR)/pip-audit -r requirements-lock.txt

docker:
	docker compose -f compose.yaml config --quiet
	docker compose -f compose.yaml -f compose.cuda.yaml config --quiet
	docker compose -f compose.yaml build --pull audiodoc

installer:
	$(PYTHON) -m pytest -q tests/unit/project/test_installer.py

cov:
	$(PYTHON) -m coverage xml --fail-under=0
	$(PYTHON) scripts/coverage_gaps.py
	$(PYTHON) -m coverage report --show-missing

docs-check:
	$(PYTHON) -m scripts.check_docs
	$(PYTHON) -m pre_commit run --all-files

contract:
	$(PYTHON) -m scripts.export_openapi

check: lint types pylint deptry vulture import-lint pip-check test-no-skips \
       test-transcription-engine test-document-engine audit release-check docs-check

pip-check:
	$(PYTHON) -m pip check

# $(call run_without_skips,<target>,<kind>) runs a test target and fails when
# pytest reports a skipped test.
define run_without_skips
@log="$$(mktemp)"; status=0; \
$(MAKE) --no-print-directory $(1) >"$$log" 2>&1 || status=$$?; \
cat "$$log"; \
if grep -q '^SKIPPED' "$$log"; then \
	echo "$(2) tests must not be skipped." >&2; \
	status=1; \
fi; \
rm -f "$$log"; \
exit $$status
endef

test-no-skips:
	$(call run_without_skips,test,Unit)

test-integration-no-skips:
	$(call run_without_skips,test-integration,Integration)

test-e2e-no-skips:
	$(call run_without_skips,test-e2e,E2E)

release-check:
	PATH="$(PYTHON_SCRIPTS_DIR):$$PATH" bash scripts/build_release.sh "$(PROJECT_VERSION)"
	test -s dist/constraints.txt
	test -s dist/SHA256SUMS
	cd dist && sha256sum --check --status SHA256SUMS

build:
	PATH="$(PYTHON_SCRIPTS_DIR):$$PATH" bash scripts/build_release.sh "$(VERSION)"

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache .coverage .coverage.* coverage.xml htmlcov junit.xml dist build
