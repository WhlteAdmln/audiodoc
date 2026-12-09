# audiodoc Architecture

## 1. Purpose and request flow

audiodoc is a standalone FastAPI service with a versioned HTTP contract (see [the API reference](api.md#contract-version-and-compatibility)). It accepts audio for Whisper transcription and office/document files for text extraction from any HTTP client; animation, image, and video processing are outside this service.

Document flow:

1. `RequestIdMiddleware` validates or generates `X-Request-ID` and makes it available through a `contextvars.ContextVar`.
2. `BodySizeLimitMiddleware` limits the whole request body before multipart parsing.
3. `core/http/admission.py` validates the dedicated Bearer key and reserves one of the requests in flight that the document queue can hold before FastAPI reads the multipart body; a missing or wrong key gets `401` and a full limit gets `503` (`server_busy`) without reading the body.
4. FastAPI then reads the multipart body and spools a file larger than 1 MiB to the system temporary directory; `document_engine/http/router.py` waits for a slot in the bounded document queue and reads the `file` field into memory with the file-size limit.
5. `document_engine/runner.py` runs synchronous extraction in a child process with a memory cap, kills it when the deadline expires and keeps the slot until the child has exited.
6. `pipeline.py` checks input size/type, validates ZIP containers, and runs the extractor of the format from `extractors.REGISTRY` in the block pipeline: the extractor yields blocks (`blocks.py`), and `assembler.py` pulls them one by one, checks the deadline between them, renders each as Markdown with `rendering/markdown.py` and stops when the `TextBudget` is full.
7. `result.py` creates the JSON response.

Audio flow:

1. `core/http/admission.py` validates the separate Whisper key and bounds the transcription requests in flight by the queue size before the body is read.
2. FastAPI reads the multipart body the same way; then `transcription_engine/http/router.py` checks the model state and, inside a slot of the bounded transcription queue, copies the upload to a private temporary file in `BACKEND_TEMP_DIR` with the `MAX_AUDIO_SIZE` limit.
3. `transcription_engine/service.py` runs inference in a worker thread, checks the decoded duration, and returns `text`, `language`, and `duration`.
4. The temporary audio file is deleted by `temp_audio_file()` even when processing fails.

## 2. Application startup and shutdown

The `audiodoc/cli/` package is the supported command-line entry point: `parser.py` builds the argument parser, `main.py` dispatches the command and each command has its own module. `audiodoc run` loads the selected environment file before validating settings and starts Uvicorn with `audiodoc.main:create_app` and `factory=True`. `audiodoc/main.py` does not load `.env`; `create_app()` reads the process environment through `get_settings()` unless an explicit `Settings` object is supplied.

During lifespan startup the service sets `umask(077)`, verifies that the API keys are configured unless the explicit local-only bypass is enabled, creates a private temporary directory, removes stale service-owned audio files, and loads the Whisper model in a worker thread. The process is shut down by the ASGI server; the model is released with the process.

### Settings, factory, and CLI

`Settings` is a frozen dataclass. `load_settings(environ)` parses and validates values; `get_settings()` caches process-environment settings. Canonical keys are `AUDIODOC_AUDIO_KEY` and `AUDIODOC_DOCUMENT_KEY`. `Settings.transcription()` and `Settings.document()` build the typed engine configs `TranscriptionConfig` and `DocumentConfig`; the engines read only these configs and never import `audiodoc.config` or `audiodoc.env_readers`, which an import-linter contract enforces.

`audiodoc run` loads its env file, builds validated settings, configures logging, and starts Uvicorn. Other CLI commands are `version`, `doctor`, `init`, `pair`, `model download`, `config check`, and `service install`.

`create_app(settings=None)` accepts explicit settings or calls `get_settings()`. It stores `settings` and the two engine objects on `app.state`: `transcription_engine` (`transcription_engine/engine.py`) holds its config, the `ModelHolder`, the work queue and the upload queue; `document_engine` (`document_engine/engine.py`) holds its config, the work queue, the upload queue and the `NativeToolsProbe`. Each upload queue bounds the requests in flight. The `http/dependencies.py` module of each engine hands the resources of the engine to its routes, and `/health` and `/ready` in `api/` build their answers from `health()` and `readiness()` of the engines. Lifespan starts the transcription engine, which prepares the temporary directory, removes stale files, loads Whisper in a worker thread and starts its queue, then the document engine, which starts its queue. Shutdown stops both engines together. `ENABLE_DOCS` controls the OpenAPI and Swagger routes.

### Request flow

`RequestIdMiddleware` is outermost; the body-size middleware rejects oversized bodies before route processing. Route authentication, bounded queue admission, upload limits, and cleanup are endpoint-specific.

```mermaid
flowchart TD
    A[HTTP request] --> B[RequestIdMiddleware]
    B --> C[BodySizeLimitMiddleware]
    C --> D{POST route}
    D -->|/transcribe| T1[Audio Bearer authentication]
    T1 --> T2[Check model; acquire transcription slot]
    T2 --> T3[Save bounded upload to private temp file]
    T3 --> T4[transcription_engine/service.py: worker-thread inference]
    T4 --> T5[TranscribeResponse: text, language, duration]
    D -->|/process-document| F1[Document Bearer authentication]
    F1 --> F2[Acquire document slot; read bounded upload]
    F2 --> F3[process_document: pipeline and extractor registry]
    F3 --> F4[DocumentResponse]
    T5 --> R[Close upload; release slot; remove audio file]
    F4 --> S[Close upload; release slot]
    T1 -. errors .-> H[Registered error handlers]
    F1 -. errors .-> H
    T2 -. errors .-> H
    F2 -. errors .-> H
```

## 3. HTTP layer

| Method and path | Purpose | Authentication |
| --- | --- | --- |
| `GET /health` | Liveness and Whisper model state | None |
| `GET /ready` | Tesseract, OCR languages, DjVuLibre and model diagnostics | None |
| `POST /transcribe` | Audio transcription | `AUDIODOC_AUDIO_KEY` |
| `POST /process-document` | Document text extraction | `AUDIODOC_DOCUMENT_KEY` |

The two POST routes accept `multipart/form-data` with a required `file` field. `/process-document` also accepts optional `max_characters`, which can reduce the server's extraction budget. Successful response models retain the required fields of the contract; the optional `truncated` field is additive.

`/health` is a liveness endpoint and intentionally does not verify optional native parsers. Use the unauthenticated `/ready` to inspect Tesseract, installed language data, the DjVuLibre tools `djvused` and `ddjvu`, and `model_loaded`. The endpoint reports diagnostics; it does not automatically install or repair missing packages. Because it reveals the installed OCR languages and native tools, keep it on the private network like the rest of the API. `document_engine/native_tools.py` runs the native tool check in its own thread, at most one at a time, reuses its result for 30 seconds and lets a request wait for it at most 10 seconds before `/ready` answers `503` (`diagnostics_timeout`).

`RequestIdMiddleware` accepts only request IDs matching `[A-Za-z0-9._-]{8,64}`. Invalid or absent values are replaced with a UUID. The identifier is echoed in the `X-Request-ID` response header and added to log records. The context variable is inherited by `asyncio.to_thread` workers; the log records of a document child process are sent back and handled in such a worker, so they carry the request ID too.

Typed `BackendError` exceptions are mapped to safe public messages and status codes. Unexpected exceptions are logged server-side once, with the request ID and through the same redaction, and return a generic 500 response. `SecretsFilter` redacts configured API keys, Telegram-like token strings, and logged Bearer values from messages and tracebacks.

## 4. Whisper

`audiodoc/transcription_engine/model.py` provides `ModelHolder`, which loads one `faster-whisper` model. `service.py` executes model inference in a worker thread outside the event loop and awaits it; `transcription_engine/http/router.py` takes the slot of the bounded `WorkQueue`. Model selection, device, compute type, thread count, language, beam size, and offline mode are configured through environment variables and reach the engine as `TranscriptionConfig` from `transcription_engine/config.py`, which also lists the Whisper language codes.

`model_revisions.py` pins each supported model name to a commit of its Hugging Face repository. `audiodoc model download` downloads that revision and records the name and revision in `.audiodoc-model.json` in the model directory; without `WHISPER_MODEL_PATH`, the service downloads and loads the model selected by `WHISPER_MODEL_SIZE` at its pinned revision, and `audiodoc doctor` looks it up in the cache at that revision. `audiodoc doctor` reports the recorded name and revision of a configured model directory and the pinned name and revision of a model found in the cache; a configured directory without this file is reported as an unknown revision. Changing a pinned revision is a reviewed code change.

For an offline deployment, pre-download the model to a local directory and set `WHISPER_MODEL_PATH` and `WHISPER_OFFLINE=true`. `local_files_only=true` prevents an implicit model download. The machine must still have all model files and runtime dependencies installed before network egress is blocked.

`temp_files.py` creates a private directory and files with restrictive permissions. Files use generated names and are deleted after processing; stale cleanup only touches files matching the service's own naming convention.

## 5. Document Engine

`audiodoc/document_engine/` is independent of the HTTP layer, transcription, and configuration packages.

Processing order is detection → container guards → extractor registry → result. Supported formats are PDF, DOCX, XLSX, PPTX, ODT, ODS, ODP, EPUB, FB2, DJVU, TXT, MD, HTML, XML, CSV, and RTF. PDF pages that draw content but have no text layer and DJVU pages without a text layer use Tesseract OCR; a blank PDF page is skipped. Each PDF and DJVU page gets a page label. Standalone images and legacy binary Office formats are unsupported.

The PDF and DJVU extractors yield a page section and a paragraph for each page with text and read the next page only when the assembler asks for more blocks; the DOCX, XLSX, PPTX, ODT, ODS and ODP extractors yield paragraphs, tables and slide and sheet sections, DOCX, ODT, PPTX and ODP also headings and nested lists, DOCX also formulas in LaTeX, PPTX and ODP also speaker notes, and a row or column cap yields an omission after the table of its sheet; the HTML, EPUB and FB2 extractors yield headings, paragraphs, quotes and tables, HTML and EPUB also nested lists, EPUB after a chapter section without a label; the XML, TXT, MD and RTF extractors yield paragraphs, and the CSV extractor yields one table. The assembler cuts a paragraph at the last character that fits and a table at the last row that fits, and its state is explicit (`Collecting`, `Stopped`). XLSX and ODS sheets have independent row and column caps, and content past a cap marks the result truncated; a DOCX table row wider than `MAX_TABLE_ROW_CELLS` grid cells rejects the document with `400`, and DOCX tables have no row cap and PPTX tables no cap. A DJVU text layer is cut at its byte cap and marks the result truncated. PDF rendering calculates a safe DPI before allocating the raster image; OCR checks dimensions before copying frames; DJVU process output, time, render dimensions, and TIFF size are bounded.

## 6. Limits and security boundaries

- Audio and document routes use distinct Bearer keys. Startup fails closed unless both are configured or `ALLOW_UNAUTHENTICATED=true` is deliberately enabled for local development.
- Audio uploads default to 25 MiB and 600 seconds. Document uploads are limited to a fixed 50 MiB, and PDF and DJVU documents to 500 pages; no setting changes these limits.
- Document extraction has a fixed 180-second deadline, two concurrent documents, and a 2,000,000-character server budget that no setting changes; only the length of the waiting queue is configurable, through `MAX_WAITING_DOCUMENTS`. A client may further reduce the text budget through `max_characters`.
- Each document is extracted in a child process forked from a multiprocessing fork server. On Linux its data memory is capped at 2 GiB (`MAX_DOCUMENT_MEMORY`); other platforms do not enforce the cap. The child is killed when the deadline expires, which returns `processing_timeout`; a parser that runs out of memory or a child that dies without a result returns `payload_too_large`. Before the child is killed it is suspended, and every external program it has started (Tesseract, DjVuLibre) is killed with it, so no work of a stopped document outlives its deadline.
- ZIP member count (10,000), decompressed size (200 MiB), individual member size (50 MiB), and compression ratio (100) are capped. A nested ZIP archive is rejected, except an Office package (`.docx`, `.xlsx`, `.pptx` and their macro variants) in an `embeddings/` folder, where Office keeps native charts; it is checked like any other member and never extracted. XLSX/ODS ranges, PDF/DJVU rendering, OCR images, and external program output are also limited.
- External programs (Tesseract, DjVuLibre) receive only `PATH`, the locale variables, `TMPDIR`, `TESSDATA_PREFIX` and `OMP_THREAD_LIMIT` from the environment, so they never see the API keys; their stderr is read through a pipe, and only its first 4096 bytes are kept for the logs.
- Audio is decoded only from a local file and only by the FFmpeg demuxers for common audio and video containers (AAC, AIFF, AMR, ASF, AVI, FLAC, Matroska/WebM, MP4/MOV, MP3, MPEG, MPEG-TS, Ogg, WAV, W64, WavPack); playlists, concat lists and network protocols are rejected as `invalid_audio`.
- The code does not configure a public network bind. Bind Uvicorn to a private/VPN address or loopback behind a TLS proxy; apply the `deploy/` examples only after adapting them to the actual network and host.
- The systemd example runs the process as an unprivileged account, makes application files read-only, grants write access only to the temp directory and, in the system unit, to its cache directory (`CacheDirectory=audiodoc`), where `HF_HOME` points and the model is downloaded, sets resource quotas, and blocks service egress except explicit private addresses.

## 7. Logging and request correlation

The root logger uses a consistent format with the request ID. The request ID is generated or validated by middleware and is echoed to the caller. `SecretsFilter` is attached to root handlers so messages from this project and third-party libraries pass through redaction. Do not log uploaded content, extracted text, transcripts, authorization headers, or uncleaned filenames. Under systemd, logs are available through `journalctl -u audiodoc`.

## 8. Dependencies and package layout

- `api/`: the `/health` and `/ready` routes that combine the data of the engines, the startup check of the API keys, request IDs and middleware.
- `cli/`: the `audiodoc` command-line parser and one module per command; the `model` command and the Whisper options of `init` come from the transcription engine.
- `config/`: environment-backed settings and the engine configs built from them.
- `core/`: the engine-neutral kernel that both engines share: deadlines, bounded work queues, type validation, the base errors with their generic messages, the diagnostic check type and API key splitting; `core/http/` holds the HTTP code that both engines' routes share: request admission with the key check, limited uploads, the error response schema, the error handlers and the ASGI names. It imports no other `audiodoc` module; an import-linter contract enforces this.
- `document_engine/`: the engine object that owns the document queues and the cached native tool check and reports its readiness, the HTTP router with its response schema (`http/`), config, limits, detection, guards, OCR, extractors, the document blocks with their assembler and renderers, pipeline, native tool diagnostics with their install commands, text decoding, the text budget, isolated child-process calls, limited subprocesses, safe logging, and the document errors with their public messages.
- `transcription_engine/`: the engine object that owns the Whisper model, the audio storage and the transcription queues and reports its health and readiness, the HTTP router with its response schema (`http/`), config with the Whisper language codes, Whisper model, pinned model revisions, threaded recognition, temporary files, the Whisper model and CUDA diagnostics, the command-line parts (`cli.py`: the `model` command and the Whisper options and settings of `init`), and the transcription errors with their public messages.
- Top-level modules: `main.py` (application factory and lifecycle), `__main__.py` (`python -m audiodoc`), `logging_setup.py` (logging setup with request IDs), `log_filters.py` (secret redaction in log records), `doctor.py` (collects the installation diagnostics of the system and both engines) and `system_diagnostics.py` (system checks), `service.py` (systemd unit rendering and installation) and `env_readers.py` (environment readers).
- `tests/`: contract, unit, integration and end-to-end (`tests/e2e/`, the real Whisper model) checks.

```text
audiodoc/
├── audiodoc/
│   ├── api/
│   ├── cli/
│   ├── config/
│   ├── core/
│   ├── document_engine/
│   │   ├── detection/
│   │   ├── errors/
│   │   ├── extractors/
│   │   ├── guards/
│   │   ├── http/
│   │   ├── ocr/
│   │   ├── rendering/
│   │   ├── assembler.py
│   │   ├── blocks.py
│   │   ├── config.py
│   │   ├── diagnostics.py
│   │   ├── engine.py
│   │   ├── isolated_call.py
│   │   ├── limits.py
│   │   ├── messages.py
│   │   ├── native_tools.py
│   │   ├── pipeline.py
│   │   ├── result.py
│   │   ├── runner.py
│   │   ├── safe_log.py
│   │   ├── subprocess_runner.py
│   │   ├── text_budget.py
│   │   └── text_encoding.py
│   ├── transcription_engine/
│   │   ├── http/
│   │   ├── cli.py
│   │   ├── config.py
│   │   ├── diagnostics.py
│   │   ├── engine.py
│   │   ├── errors.py
│   │   ├── messages.py
│   │   ├── model.py
│   │   ├── model_revisions.py
│   │   ├── service.py
│   │   └── temp_files.py
│   ├── __main__.py
│   ├── doctor.py
│   ├── env_readers.py
│   ├── log_filters.py
│   ├── logging_setup.py
│   ├── main.py
│   ├── service.py
│   └── system_diagnostics.py
├── deploy/
├── docs/
├── tests/
├── .env.example
├── pyproject.toml
├── requirements.txt
├── requirements-build.in
├── requirements-build.txt
├── requirements-dev.txt
├── requirements-lock.txt
└── requirements-release.txt
```

## 9. Invariants

Each rule below must hold for every request; the test file named after it checks it. A change that breaks one of these rules breaks that test.

- The document pipeline validates the input, detects the format, checks ZIP containers and only then calls the extractor and builds the result: `tests/unit/document_engine/test_pipeline.py`.
- The whole request body is limited before multipart parsing: `tests/unit/api/test_middleware.py`.
- An upload is never read or saved past its file-size limit: `tests/unit/core/http/test_limited_upload.py`.
- A document one byte over the size limit is rejected with status 413: `tests/unit/document_engine/test_pipeline.py`.
- ZIP member count, member size, total size and compression ratio are capped: `tests/unit/document_engine/guards/test_zip_archive.py`.
- Extracted text never exceeds the character budget, and a cut text is marked as truncated: `tests/unit/document_engine/test_text_budget.py`.
- A client `max_characters` can only lower the server budget; an invalid value is rejected: `tests/unit/document_engine/test_pipeline.py`.
- Sheet extraction never adds more rows than its cap: `tests/unit/document_engine/extractors/test_xlsx.py` and `tests/unit/document_engine/extractors/odf/test_ods.py`.
- XLSX extraction reads at most one row and one column past the fixed caps: `tests/unit/document_engine/extractors/test_xlsx.py`.
- An expired deadline raises `ProcessingTimeoutError` with the code `processing_timeout`, never a partial result: `tests/unit/document_engine/test_pipeline.py`.
- A child process that outlives its deadline is killed together with the external programs it has started, and one that runs out of memory is reported as such: `tests/unit/document_engine/test_isolated_call.py`.
- Every typed error returns its status, its public message and its code: `tests/unit/core/http/test_error_handlers.py`.
- An unexpected exception returns a generic 500 response without private details: `tests/unit/core/http/test_error_handlers.py`.
- `/ready` needs no API key: `tests/unit/api/test_ready.py`.
- Each POST route accepts only its own Bearer key, and startup fails closed without keys: `tests/unit/api/test_auth.py`.
- A POST route rejects a missing key before it reads the body and bounds the requests in flight: `tests/unit/core/http/test_admission.py`.
