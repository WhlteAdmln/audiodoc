# Configuration reference

`$AUDIODOC_HOME/.env` (by default `~/audiodoc/.env`) contains backend settings. Start with `.env.example`, keep the file readable only by the service administrator/account, and never commit real secrets. For a manually managed single-user install, use `chmod 600 .env`; a dedicated system service may use `root:audiodoc` with mode `640` as described in [Production deployment](operations.md#production-deployment).

`audiodoc run`, `audiodoc config check` and `audiodoc doctor` read settings from these sources in order of precedence:

1. The process environment.
2. The file given with `audiodoc run --env-file PATH` (`audiodoc run` only); the command stops when this file does not exist.
3. `$AUDIODOC_HOME/.env`.
4. `.env` in the current working directory.

A source never overrides a value that an earlier source has already set, so the first source that sets a variable wins. Any other file that does not exist is skipped, and a file that is the same as an earlier one is read only once.

Generate independent keys for audio and documents:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set the generated values in `AUDIODOC_AUDIO_KEY` and `AUDIODOC_DOCUMENT_KEY`. Only the keys of the engines listed in `AUDIODOC_ENGINES` are required, and they must be different only when both engines run. The keys must be different, at least 16 characters long and contain only ASCII characters; the service refuses to start with a shorter key, because the log redaction would miss it, and with a non-ASCII key, because HTTP clients cannot send it in the `Authorization` header in a form the service can match. `audiodoc config check` reports the same problems. `AUDIODOC_HOME` is read from the process environment before the `.env` file is loaded; it selects the application home containing `.env`, `.venv`, `tmp/`, and `models/`.

## Environment settings

The defaults below match `.env.example` and the CLI defaults. `AUDIODOC_HOST` and `AUDIODOC_PORT` are not in `.env.example`: their defaults come from the CLI, and `audiodoc init` writes both to `.env`. Empty means that no value is supplied in `.env`.

| Variable | Default | Purpose | Example |
| --- | --- | --- | --- |
| `AUDIODOC_HOME` | `~/audiodoc` | Application home; set in the process environment, not in `.env` | `AUDIODOC_HOME=/opt/audiodoc` |
| `AUDIODOC_HOST` | `127.0.0.1` | Bind address used by the `audiodoc run` command and the default URL printed by `audiodoc pair`; a value with spaces stops `audiodoc run` | `AUDIODOC_HOST=10.8.0.1` |
| `AUDIODOC_PORT` | `8000` | Listen port used by the CLI and the default URL printed by `audiodoc pair`; a value outside 1 to 65535 stops `audiodoc run` | `AUDIODOC_PORT=8000` |
| `AUDIODOC_ENGINES` | `transcription,document` | Comma-separated list of the engines that run, `transcription` and `document`; names are trimmed and lowercased, and an empty list, an unknown name or a repeated name fails at startup. A disabled engine does not start (for transcription: no temporary audio directory and no model download or load), its key is not required, `audiodoc doctor` skips its checks, and its route answers `503` with the code `engine_disabled` | `AUDIODOC_ENGINES=document` |
| `AUDIODOC_AUDIO_KEY` | empty | Bearer key for `POST /transcribe`; required unless the local authentication bypass is enabled | `AUDIODOC_AUDIO_KEY=<random-audio-key>` |
| `AUDIODOC_DOCUMENT_KEY` | empty | Separate Bearer key for `POST /process-document` | `AUDIODOC_DOCUMENT_KEY=<random-document-key>` |
| `ALLOW_UNAUTHENTICATED` | `false` | Local-development authentication bypass; never enable on a production server | `ALLOW_UNAUTHENTICATED=false` |
| `BACKEND_TEMP_DIR` | `$AUDIODOC_HOME/tmp` | Private directory for the copy of each audio upload during transcription; relative paths resolve under `AUDIODOC_HOME`. Multipart uploads larger than 1 MiB and the working files of OCR and DjVu extraction go to the system temporary directory (`TMPDIR`) instead | `BACKEND_TEMP_DIR=/var/tmp/audiodoc` |
| `MAX_AUDIO_SIZE` | `26214400` | Maximum audio upload size in bytes (25 MiB) | `MAX_AUDIO_SIZE=20971520` |
| `MAX_AUDIO_DURATION` | `600` | Maximum audio duration in seconds | `MAX_AUDIO_DURATION=300` |
| `MAX_CONCURRENT_TRANSCRIPTIONS` | `1` | Number of active transcription jobs and of Whisper model workers; the workers share the model weights, but each extra worker runs its own `WHISPER_CPU_THREADS` threads and holds the working memory of one more transcription | `MAX_CONCURRENT_TRANSCRIPTIONS=1` |
| `MAX_WAITING_TRANSCRIPTIONS` | `4` | Maximum transcription jobs waiting in the queue; with `MAX_CONCURRENT_TRANSCRIPTIONS` it also bounds the transcription requests in flight, uploads included | `MAX_WAITING_TRANSCRIPTIONS=2` |
| `MAX_WAITING_DOCUMENTS` | `4` | Maximum document jobs waiting in the queue; with the two concurrent document jobs it also bounds the document requests in flight, uploads included | `MAX_WAITING_DOCUMENTS=2` |
| `WHISPER_MODEL_SIZE` | `small` | Model identifier used when `WHISPER_MODEL_PATH` is empty; only the Systran models offered by `audiodoc model download` are supported | `WHISPER_MODEL_SIZE=small` |
| `WHISPER_MODEL_PATH` | empty | Path to a pre-downloaded local Whisper model; takes precedence over the model size; relative paths resolve under `AUDIODOC_HOME` | `WHISPER_MODEL_PATH=/opt/audiodoc/models/small` |
| `WHISPER_DEVICE` | `cpu` | Inference device | `WHISPER_DEVICE=cpu` |
| `WHISPER_COMPUTE_TYPE` | `int8` | Compute type compatible with the selected device | `WHISPER_COMPUTE_TYPE=int8` |
| `WHISPER_OFFLINE` | `false` | Loads only local model files and prevents model downloads | `WHISPER_OFFLINE=true` |
| `WHISPER_CPU_THREADS` | `6` | CPU threads used by Whisper; keep it at most the CPUs available to audiodoc (`.env.example` sets `2` for the Compose limit `AUDIODOC_CPU_LIMIT=2.0`) | `WHISPER_CPU_THREADS=2` |
| `WHISPER_LANGUAGE` | `ru` | Language of the audio as a code that Whisper supports, such as `ru` or `en`, or `auto` to detect the language from the first 30 seconds; the value is trimmed and lowercased, and any other value fails at startup | `WHISPER_LANGUAGE=auto` |
| `WHISPER_BEAM_SIZE` | `5` | Whisper beam size | `WHISPER_BEAM_SIZE=5` |
| `WHISPER_TIMEOUT` | `180` | Deadline in seconds for one transcription; it starts before the audio is decoded and covers decoding, inference and the collection of segments | `WHISPER_TIMEOUT=180` |
| `ENABLE_DOCS` | `false` | Enables `/docs` and `/openapi.json`; keep disabled on production deployments unless access is restricted | `ENABLE_DOCS=false` |
| `LOG_LEVEL` | `INFO` | Python logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`) for the service and Uvicorn, access lines included; any other value stops `audiodoc run` | `LOG_LEVEL=INFO` |

Every integer setting must be at least `1`; a smaller value fails at startup.

Multiple comma-separated values are accepted for each current key during a rotation window. Do not combine the audio and document keys.

The Document Engine also enforces limits that are not environment settings, including document size, page count, extracted characters, processing deadline, the memory cap of the extraction process (Linux only), and active document workers. See `audiodoc/document_engine/limits.py` for those fixed limits.

## Generate client settings with `audiodoc pair`

Run this command on the backend host after the keys of the enabled engines have been set in its `.env`:

```bash
audiodoc pair
```

It prints the labeled values `Base URL`, `Audio key` and `Document key`, which you copy into the matching settings of your client; the key of an engine that `AUDIODOC_ENGINES` in `.env` leaves out is not printed. The default URL is derived from `AUDIODOC_HOST` and `AUDIODOC_PORT`; wildcard bind addresses are rendered as loopback in the printed URL. To override the URL (for example, with a VPN address or HTTPS hostname), use:

```bash
audiodoc pair --url http://10.8.0.1:8000
```

The command reads only `$AUDIODOC_HOME/.env`: it ignores the process environment, `--env-file` and `.env` in the current directory. For a source checkout with `.env` in the checkout, run `AUDIODOC_HOME="$PWD" audiodoc pair` from the checkout. During a key rotation it prints only the newest key of each list, the last one in `OLD_KEY,NEW_KEY`. The command requires the keys of the enabled engines to be configured. Its output contains live credentials: treat it as a secret, transfer it to the client host through a protected channel, and do not paste it into tickets, logs, or shared terminal recordings. The URL must be the base URL only, without `/transcribe` or `/process-document`.

For server limits, network layouts, end-to-end verification, and key rotation, see [Connecting a client](connecting-a-client.md). For service startup, file permissions, and production hardening, see [Operations](operations.md).
