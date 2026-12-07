# Transcription engine

The transcription engine turns an audio upload into text with Whisper. It lives in `audiodoc/transcription_engine/` and depends only on itself, the engine-neutral kernel `audiodoc/core/` and the third-party packages listed below, so it can move into its own project. The application in `audiodoc/main.py` builds it from the settings, starts and stops it and mounts its router.

## Public interface

- `TranscriptionEngine` (`audiodoc/transcription_engine/engine.py`) takes a `TranscriptionConfig` and owns the `ModelHolder`, the private audio storage, the work queue (`queue`) and the queue that bounds the requests in flight (`uploads`). `startup()` prepares the storage, removes stale files, loads the model in a worker thread and opens the work queue; `shutdown()` rejects new work and waits for the admitted work. `health()` returns the configured model name and whether the model is loaded; `readiness()` returns whether the model is loaded.
- `router` (`audiodoc/transcription_engine/http/router.py`) serves `POST /transcribe` with the response schema `TranscribeResponse` (`audiodoc/transcription_engine/http/schemas.py`). Its dependencies in `audiodoc/transcription_engine/http/dependencies.py` read the engine from `app.state.transcription_engine`, so the application stores the engine there before it mounts the router.
- `transcribe_file()` (`audiodoc/transcription_engine/service.py`) decodes a saved audio file and transcribes it within the deadline; it returns the text, the language and the duration.
- `check_whisper_model()` and `check_cuda_device()` (`audiodoc/transcription_engine/diagnostics.py`) return the diagnostic checks of `audiodoc doctor`.
- `audiodoc/transcription_engine/cli.py` holds the command-line parts: the arguments and the handler of the `model` command and the Whisper options and `.env` lines of `init`.
- `MODEL_REVISIONS` (`audiodoc/transcription_engine/model_revisions.py`) pins the revision of each Whisper model that the engine downloads.

## Config

`TranscriptionConfig` (`audiodoc/transcription_engine/config.py`) is a frozen dataclass; `Settings.transcription()` builds it from the environment. The engine reads no environment variable itself.

| Field | Setting |
| --- | --- |
| `model.size` | `WHISPER_MODEL_SIZE` |
| `model.path` | `WHISPER_MODEL_PATH` |
| `model.device` | `WHISPER_DEVICE` |
| `model.compute_type` | `WHISPER_COMPUTE_TYPE` |
| `model.cpu_threads` | `WHISPER_CPU_THREADS` |
| `model.offline` | `WHISPER_OFFLINE` |
| `limits.max_size` | `MAX_AUDIO_SIZE` |
| `limits.max_duration` | `MAX_AUDIO_DURATION` |
| `limits.timeout` | `WHISPER_TIMEOUT` |
| `limits.max_concurrent` | `MAX_CONCURRENT_TRANSCRIPTIONS` |
| `limits.max_waiting` | `MAX_WAITING_TRANSCRIPTIONS` |
| `language` | `WHISPER_LANGUAGE` |
| `beam_size` | `WHISPER_BEAM_SIZE` |
| `temp_dir` | `BACKEND_TEMP_DIR` |
| `key` | `AUDIODOC_AUDIO_KEY` |

The defaults and the allowed values are in [Configuration](configuration.md).

## Errors and codes

The engine raises subclasses of `AppError` (`audiodoc/core/errors.py`); the error handlers turn each into `{"detail": ..., "code": ...}` with its status. The public messages are in `audiodoc/transcription_engine/messages.py`.

| Error | Code | Status |
| --- | --- | ---: |
| `InvalidAudioError` | `invalid_audio` | 400 |
| `AudioTooLongError` | `audio_too_long` | 400 |
| `ModelNotReadyError` | `model_not_ready` | 503 |
| `TranscriptionTimeoutError` | `transcription_timeout` | 504 |

The kernel adds `unauthorized`, `server_busy`, `engine_disabled`, `payload_too_large`, `invalid_request` and `internal_error`; [HTTP API](api.md#machine-readable-error-codes) describes every code.

## Limits

- An upload larger than `limits.max_size` is rejected with `payload_too_large` before it is saved past the limit.
- Audio longer than `limits.max_duration` is rejected with `audio_too_long`.
- One transcription, decoding included, must finish within `limits.timeout` seconds.
- `limits.max_concurrent` transcriptions run and `limits.max_waiting` wait; a request beyond them gets `server_busy` before its body is read.

## Third-party dependencies

- `faster_whisper` and `ctranslate2` load and run the model and count the CUDA devices; the engine imports them with `importlib` when it needs them.
- `av` decodes the audio, and `numpy` holds the decoded samples.
- `fastapi` and `pydantic` serve the router and its schema.

## Boundaries

The import-linter contract "Transcription engine has no forbidden dependencies" in `pyproject.toml` forbids imports of `audiodoc.api`, `audiodoc.main`, `audiodoc.document_engine`, `audiodoc.config`, `audiodoc.env_readers`, `audiodoc.cli`, `audiodoc.doctor` and `audiodoc.system_diagnostics`, and of the document libraries `pymupdf`, `docx`, `pptx`, `openpyxl`, `ebooklib`, `bs4`, `odf`, `striprtf`, `pytesseract`, `PIL`, `defusedxml` and `psutil`. import-linter sees only `import` statements, not `importlib.import_module()` calls. `make test-transcription-engine` runs the tests of the engine without the other engine or the application.

## Kernel modules an extracted engine copies

- `audiodoc/core/deadline.py`, `audiodoc/core/diagnostics.py`, `audiodoc/core/errors.py`, `audiodoc/core/keys.py`, `audiodoc/core/messages.py`, `audiodoc/core/validation.py` and `audiodoc/core/work_queue.py`.
- `audiodoc/core/http/admission.py`, `audiodoc/core/http/limited_upload.py` and `audiodoc/core/http/schemas.py`.
- `audiodoc/core/http/error_handlers.py` and `audiodoc/core/http/asgi.py`, which the application that serves the router registers with `register_error_handlers()`.
