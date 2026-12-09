# audiodoc HTTP API

Base URL is `http://HOST:PORT` inside a trusted private network or VPN, or an HTTPS URL in front of a TLS proxy. Processing endpoints require their dedicated `Authorization: Bearer <key>` header. Do not reuse the same secret for both endpoints.

audiodoc is a standalone HTTP service: any client that follows this contract can use it. Clients send `POST` requests as `multipart/form-data`. The uploaded file field is named `file`. A client does not need to send any of the optional headers or fields described below. The [contract version and compatibility](#contract-version-and-compatibility) section says which changes a client can rely on.

## Machine-readable error codes

Every HTTP error response of the service returns `detail` together with a stable `code`:

```json
{"detail":"...", "code":"..."}
```

Clients should use `code` for programmatic handling and may continue to display `detail` to users.

| Code | Status | Endpoint | Meaning |
| --- | ---: | --- | --- |
| `internal_error` | 500 | Any endpoint, `/health` and `/ready` included | Unexpected internal failure |
| `engine_disabled` | 503 | Both processing endpoints | The engine behind the endpoint is disabled on this server by `AUDIODOC_ENGINES`; the request is answered before its key is checked or its body is read, and no `Retry-After` is returned |
| `server_busy` | 503 | Both processing endpoints | The bounded work queue is full, or as many requests as it holds are already in flight; `Retry-After: 30` is returned |
| `document_rejected` | 400 | `/process-document` | The document cannot be processed |
| `unsupported_format` | 400 | `/process-document` | The format is not supported |
| `payload_too_large` | 413 | Both processing endpoints | The upload or processing payload exceeds its configured limit |
| `processing_timeout` | 504 | `/process-document` | Document processing, one OCR page or one DjVuLibre command exceeded its time limit |
| `dependency_missing` | 503 | `/process-document` | A required native dependency is unavailable |
| `invalid_audio` | 400 | `/transcribe` | The uploaded file is not decodable audio |
| `audio_too_long` | 400 | `/transcribe` | The uploaded audio exceeds the configured duration |
| `model_not_ready` | 503 | `/transcribe` | The Whisper model is not ready |
| `diagnostics_timeout` | 503 | `/ready` | The native tool check did not finish within 10 seconds; `Retry-After: 30` is returned |
| `transcription_timeout` | 504 | `/transcribe` | Transcription exceeded its deadline |
| `unauthorized` | 401 | Both processing endpoints | The key is missing or invalid; `WWW-Authenticate: Bearer` is returned |
| `invalid_request` | 422 | Both processing endpoints | The multipart form misses a field or has an invalid value, such as an out-of-range `max_characters` |
| `not_found` | 404 | Any path | No endpoint has the requested path |
| `method_not_allowed` | 405 | Any endpoint | The endpoint does not accept the HTTP method |
| `http_error` | Any other 4xx or 5xx | Any endpoint | Another HTTP error of the framework |

Request-size rejections raised before the request body is parsed use `payload_too_large` with the detail `Request body too large`. Request validation errors return a generic `detail` and do not list the invalid fields.

## `GET /health`

Unauthenticated liveness endpoint. It reports the configured model identifier and whether the model has loaded. When `WHISPER_MODEL_PATH` is set, `model` is the local model directory name; otherwise it is `WHISPER_MODEL_SIZE`.

Example response:

```json
{"status":"ok","model":"small","loaded":true}
```

When the transcription engine is disabled, the response has only `status`. This endpoint does not check Tesseract or DjVuLibre. Use `/ready` for that diagnostic. The model name stays in the unauthenticated response on purpose: the installer, CI and orchestrators read it without a key, so keep the service on the private network.

## `GET /ready`

Unauthenticated diagnostic endpoint, like `/health`. Reports whether Tesseract is installed, which language data it can see, whether all required DjVuLibre programs are on `PATH`, and whether the Whisper model is loaded.

Example response (actual booleans/languages depend on the host):

```json
{"tesseract":true,"languages":["eng","osd","rus"],"djvulibre":true,"model_loaded":true}
```

When the transcription engine is disabled, `model_loaded` is left out; when the document engine is disabled, `tesseract`, `languages` and `djvulibre` are left out and the native tool check does not run. An absent tool or language is reported as a diagnostic value; the endpoint does not install packages. The response reveals the installed OCR languages and native tools on purpose, so keep the endpoint on the private network like the rest of the API.

The native tool check runs in its own thread, at most one at a time, and its result is reused until 30 seconds have passed since the check started, so frequent `/ready` requests do not start `tesseract --list-langs` again and do not take threads from transcription and document work. A request waits for the check at most 10 seconds; after that it gets `503` with the code `diagnostics_timeout` and `Retry-After: 30`, and the next request reuses the same check when it finishes.

## `POST /transcribe`

Recognizes an audio file. Authentication key: `AUDIODOC_AUDIO_KEY`.

Accepted containers: AAC, AIFF, AMR, ASF, AVI, FLAC, Matroska/WebM, MP4/MOV (including M4A), MP3, MPEG, MPEG-TS, Ogg (including Opus), WAV, W64 and WavPack. Other inputs, including playlists and concat lists, are rejected as `invalid_audio`.

Request:

```bash
curl -X POST \
  -H "Authorization: Bearer <AUDIODOC_AUDIO_KEY>" \
  -F "file=@voice.ogg" \
  http://HOST:8000/transcribe
```

Response `200`:

```json
{"text":"recognized text","language":"ru","duration":12.3}
```

| Status | Meaning |
| ---: | --- |
| 400 | Audio is unreadable (`invalid_audio`) or exceeds `MAX_AUDIO_DURATION` (`audio_too_long`) |
| 401 | Missing or invalid audio key (`unauthorized`); the request body is not read |
| 413 | Upload or request body exceeds `MAX_AUDIO_SIZE` or the request-size limit (`payload_too_large`) |
| 422 | The multipart form has no `file` field (`invalid_request`) |
| 503 | The transcription engine is disabled (`engine_disabled`), the Whisper model is not loaded (`model_not_ready`), or the bounded work queue is full (`server_busy`; `Retry-After: 30`) |
| 504 | Transcription deadline elapsed (`transcription_timeout`) |
| 500 | Unexpected internal failure (`internal_error`); implementation details are not returned |

## `POST /process-document`

Extracts the text of a supported document as Markdown. Authentication key: `AUDIODOC_DOCUMENT_KEY`.

Request without the optional text budget:

```bash
curl -X POST \
  -H "Authorization: Bearer <AUDIODOC_DOCUMENT_KEY>" \
  -F "file=@document.pdf" \
  http://HOST:8000/process-document
```

Optional multipart field `max_characters` is an integer between 1 and the server maximum. It can only reduce extraction work; it cannot raise the configured server limit. Old clients that omit this field continue to work.

```bash
curl -X POST \
  -H "Authorization: Bearer <AUDIODOC_DOCUMENT_KEY>" \
  -F "file=@document.pdf" \
  -F "max_characters=12288" \
  http://HOST:8000/process-document
```

Response `200`:

```json
{"format":"pdf","text":"extracted text","characters":1234,"truncated":false}
```

`format`, `text`, and `characters` are the required fields of the response. `truncated` is an additional boolean field; clients written before it may ignore it. `characters` is the length of the returned text.

`text` is Markdown: CommonMark with GFM tables. Blocks are separated by a blank line, and text outside tables is not escaped. A line break inside a heading or a list item becomes a space. A DOCX formula is LaTeX: an inline formula stays in its sentence between `$`, and a display formula is a block between `$$`, or stays in its table cell between `$$`. A table is a GFM table whose first row is the header; a `|` in a cell is escaped and a line break in a cell becomes a space. A page and a slide start with the HTML comments `<!-- Страница N -->` and `<!-- Слайд N -->`, and a sheet, a chapter with a title and a file start with a second-level heading `## <label>`. `characters` and `max_characters` count the Markdown characters, and a cut never splits a table row.

| Status | Meaning |
| ---: | --- |
| 400 | Empty, corrupt, prohibited XML, or unsupported document (`document_rejected`, `unsupported_format`) |
| 401 | Missing or invalid document key (`unauthorized`); the request body is not read |
| 413 | Document processing payload or request body exceeds its configured limit, or extraction exceeds the memory cap of its child process (`payload_too_large`) |
| 422 | The multipart form has no `file` field or an invalid `max_characters` (`invalid_request`) |
| 503 | The document engine is disabled (`engine_disabled`), a required native dependency is missing (`dependency_missing`), or the bounded work queue is full (`server_busy`; `Retry-After: 30`) |
| 504 | The fixed 180-second document deadline elapsed and the extraction process was stopped, or the OCR of one page or one DjVuLibre command exceeded its own 60-second limit (`processing_timeout`) |
| 500 | Unexpected internal failure (`internal_error`); implementation details are not returned |

### Supported formats

PDF (OCR for pages without a text layer), DOCX, XLSX, PPTX, ODT, ODS, ODP, EPUB, FB2, DJVU (OCR for pages without a text layer), TXT, MD, RTF, HTML, XML, CSV.

TXT, MD and CSV are read as UTF-8 with or without a BOM; a file that is not valid UTF-8 is read as windows-1251. Other encodings are not detected. A file without a known extension is treated as text when its first 4096 bytes have no NUL byte and are UTF-8, or, when they are not UTF-8, have no control character other than tab, line feed, form feed and carriage return.

Unsupported: legacy Office binary formats `.doc`, `.xls`, `.ppt`, and standalone image files. Image, animation, and video processing are outside this service.

## Optional correlation header: `X-Request-ID`

A client may send an identifier containing 8–64 ASCII letters, digits, dots, underscores, or hyphens. The backend validates it, generates a UUID when absent/invalid, echoes it in the response header, and includes it in log records. Do not put personal data or secrets in this value.

## Authentication

- `/health` and `/ready` are intentionally unauthenticated.
- `/process-document` uses `AUDIODOC_DOCUMENT_KEY`.
- `/transcribe` uses `AUDIODOC_AUDIO_KEY`.
- `ALLOW_UNAUTHENTICATED=true` is only for isolated local development and must remain `false` in production.

## Contract version and compatibility

The HTTP contract is the OpenAPI document `contract/openapi.json` in the repository. Its `info.version` is the contract version, currently `2`. Version `2` returns the `text` of `/process-document` as Markdown instead of plain text. The contract tests check that the service matches this document, so a change of the API changes the document in the same pull request.

Within one contract version:

- The paths, the multipart field `file`, the required fields of successful responses and the meaning of existing error codes stay unchanged.
- New optional request fields and headers, new response fields and new error codes may be added.
- A client ignores response fields it does not know and handles an unknown `code` by its HTTP status.

A change that breaks these rules raises the contract version and is listed in the changelog.
