# audiodoc

A standalone HTTP service for Whisper audio transcription and document text extraction.

A FastAPI service with a versioned HTTP contract. It exposes `/transcribe` for audio and `/process-document` for document text to any client that follows the [HTTP API](docs/api.md).

This documentation describes the `main` branch, which can hold changes listed under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md) that no release has yet. The installer installs the latest release, so read the documentation of its tag, for example `https://github.com/WhlteAdmln/audiodoc/tree/v0.4.0`.

## Features

- Speech recognition with `faster-whisper`.
- Text extraction as Markdown from PDF (including OCR), DOCX, XLSX, PPTX, ODT, ODS, ODP, EPUB, FB2, DJVU (including OCR), TXT, Markdown, HTML, XML, CSV, and RTF.
- Separate Bearer keys for Whisper and Document Engine.
- Bounded upload sizes, processing time, extracted text, and work queues.
- Dependency diagnostics at `/ready`, request correlation with `X-Request-ID`, and log-secret redaction.

Legacy Office formats (`.doc`, `.xls`, `.ppt`) and standalone images are unsupported. Image, animation, and video processing are outside this service.

## Requirements

Python 3.11.5 or newer. On Debian/Ubuntu, install the native OCR and DJVU tools:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng djvulibre-bin
```

## Installation

### 1. Release installer

The installer verifies release checksums and installs into `~/audiodoc/.venv` by default. It requires Linux with glibc, Python 3.11.5+, `venv`, `curl`, and `sha256sum` (Alpine is unsupported). Download and inspect it before running:

```bash
curl -fsSLo install.sh https://raw.githubusercontent.com/WhlteAdmln/audiodoc/main/install.sh
less install.sh
sh install.sh --no-model --systemd
```

Use `--model`, `--device`, `--compute-type`, `--host`, and `--port` to configure the install; `--no-model` skips the model download. `--systemd` creates a per-user unit but does not enable or start it. `--os-packages` runs the native package command that `audiodoc doctor` prints when a system dependency is missing (apt, dnf or pacman). `--upgrade` replaces the virtual environment of an existing installation with the latest release and keeps `.env`, `models/`, `tmp/` and the systemd unit; it cannot be combined with the configuration options. Set `AUDIODOC_HOME` to change the install directory. `AUDIODOC_RELEASE_URL` and `AUDIODOC_RELEASE_TAG` point the installer at a release mirror, `AUDIODOC_GITHUB_REPOSITORY` selects another GitHub repository, and `GITHUB_TOKEN` authenticates the GitHub API request for the latest release. Upgrade guidance is in [Operations](docs/operations.md#9-upgrade).

### 2. Install a release wheel

Download the wheel and `constraints.txt` from the same GitHub Release. `constraints.txt` pins every dependency with its SHA-256 hashes, so install the dependencies with hash checking first, then the wheel without dependencies, in a virtual environment:

```bash
python -m pip install --require-hashes -r constraints.txt
python -m pip install --no-deps ./audiodoc-*.whl
python -m pip check
audiodoc init
audiodoc doctor
```

`audiodoc init` writes `$AUDIODOC_HOME/.env` with mode `600` and two new random keys. `--model` (default `small`), `--device` (`cpu` or `cuda`), `--compute-type` (default `int8` on CPU and `float16` on CUDA), `--host` (default `127.0.0.1`) and `--port` (default `8000`) set the values it writes; it refuses to replace an existing `.env` unless `--force` is given, and `--force` also replaces the keys. `audiodoc doctor` checks the installation; `--offline` also requires the configured model to be available locally, as `WHISPER_OFFLINE=true` does.

### 3. Install from a source checkout

```bash
git clone https://github.com/WhlteAdmln/audiodoc.git
cd audiodoc
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --constraint requirements-lock.txt .
cp .env.example .env
chmod 600 .env
```

## Configuration

Set different random values of at least 16 characters for `AUDIODOC_AUDIO_KEY` and `AUDIODOC_DOCUMENT_KEY`, using ASCII characters only (the service refuses to start with a shorter or non-ASCII key); keep `ALLOW_UNAUTHENTICATED=false` outside local development. Generate a key with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. See [Configuration](docs/configuration.md) for every setting, defaults, examples, and the `audiodoc pair` command. See [Connecting a client](docs/connecting-a-client.md) for the values a client needs.

## Run and verify

For a local source-checkout run:

```bash
audiodoc run --host 127.0.0.1 --port 8000
curl -i http://127.0.0.1:8000/health
curl -i http://127.0.0.1:8000/ready
```

`/health` and `/ready` require no key. `/ready` reveals the installed OCR languages and native tools, so keep it on the private network like the rest of the API. Bind to a private/VPN address or loopback behind a TLS reverse proxy; do not expose the service on an untrusted network. For offline startup, prepare a local model and set `WHISPER_MODEL_PATH` and `WHISPER_OFFLINE=true`; see [Operations](docs/operations.md).

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q -m "not integration and not e2e"
python -m pytest -q -m integration
```

The first command runs the contract and unit tests, as `make test` does; a bare `python -m pytest -q` also runs the integration and end-to-end tests. Integration tests require Tesseract with `rus` and `eng` data plus DjVuLibre; they test OCR and DjVu extraction and do not use Whisper. The end-to-end test (`make test-e2e`) transcribes speech generated by eSpeak NG with the real `tiny` Whisper model, which `make test-e2e` downloads first at its pinned revision.

## Documentation

- [Architecture](docs/architecture.md) · [Архитектура](docs/architecture.ru.md)
- [HTTP API](docs/api.md) · [Configuration](docs/configuration.md)
- [Connecting a client](docs/connecting-a-client.md)
- [Operations and production deployment](docs/operations.md)
- [Transcription engine](docs/transcription-engine.md) · [Document engine](docs/document-engine.md)
- [Adding a format](docs/adding-a-format.md) · [Security checklist](docs/security-checklist.md)
