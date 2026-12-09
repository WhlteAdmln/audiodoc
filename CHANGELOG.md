# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Each entry is one short sentence that starts with a link to its issue or pull request; the details stay there.

## [Unreleased]

### Added

- [#379](https://github.com/WhlteAdmln/audiodoc/issues/379) `AUDIODOC_ENGINES` chooses which engines run; a disabled engine does not start, needs no key, is skipped by `audiodoc doctor` and answers `503` with the new code `engine_disabled`.
- [#390](https://github.com/WhlteAdmln/audiodoc/issues/390) The transcription and document engine documents describe each engine as a unit that can move into its own project, and import-linter forbids each engine the third-party libraries of the other.
- [#378](https://github.com/WhlteAdmln/audiodoc/issues/378) A test checks that `install.sh` accepts the same Whisper models as `audiodoc init` and `audiodoc model download`.
- [#389](https://github.com/WhlteAdmln/audiodoc/issues/389) `make test-transcription-engine` and `make test-document-engine` run the tests of one engine alone, and the CI test job runs both.

### Changed

- [#379](https://github.com/WhlteAdmln/audiodoc/issues/379) `audiodoc doctor` reports invalid settings as the `Configuration` check and lists the present API keys, and `audiodoc pair` names the missing keys.
- [#381](https://github.com/WhlteAdmln/audiodoc/issues/381) The deadline, the work queue, the base errors, the generic messages, the diagnostic check type and API key splitting move into the engine-neutral kernel `audiodoc.core`.
- [#382](https://github.com/WhlteAdmln/audiodoc/issues/382) The text budget, the isolated call, the limited subprocess runner, safe logging and the document errors and messages move into `audiodoc.document_engine`.
- [#383](https://github.com/WhlteAdmln/audiodoc/issues/383) The transcription package becomes `audiodoc.transcription_engine` with its own errors and messages, and `audiodoc.errors` is removed.
- [#384](https://github.com/WhlteAdmln/audiodoc/issues/384) `Settings` builds a typed config for each engine, and the engines no longer import `audiodoc.config` or `audiodoc.env_readers`.
- [#385](https://github.com/WhlteAdmln/audiodoc/issues/385) Request admission, the key check, limited uploads and the error response schema move into `audiodoc.core.http`, and `audiodoc.common` is removed.
- [#386](https://github.com/WhlteAdmln/audiodoc/issues/386) `TranscriptionEngine` and `DocumentEngine` own their queues, model holder and native tool check and start and stop them, and `NativeToolsProbe` moves into `audiodoc.document_engine`.
- [#387](https://github.com/WhlteAdmln/audiodoc/issues/387) The `/transcribe` and `/process-document` routers and their response schemas move into the `http` package of their engine, and `/health` and `/ready` read the engines' `health()` and `readiness()`.
- [#388](https://github.com/WhlteAdmln/audiodoc/issues/388) The Whisper model, CUDA, Tesseract and DjVuLibre checks, the native tool install commands, the `model` command and the Whisper options of `init` move into their engine, and the engines may not import `audiodoc.cli`, `audiodoc.doctor` or `audiodoc.system_diagnostics`.
- [#389](https://github.com/WhlteAdmln/audiodoc/issues/389) `tests/support` is split into the kernel, the two engines and the application, and the engine tests, the router tests included, run without the other engine or the application.
- [#390](https://github.com/WhlteAdmln/audiodoc/issues/390) The error handlers and the ASGI names move from `audiodoc.api` into `audiodoc.core.http`.
- [#394](https://github.com/WhlteAdmln/audiodoc/issues/394) `audiodoc.document_engine` no longer imports its pipeline and runner, so importing `audiodoc.config` loads no extractor library; callers import `process_document` and `process_document_sync` from `runner` and `pipeline`.
- [#403](https://github.com/WhlteAdmln/audiodoc/issues/403) The live request and lifespan helpers of the `audiodoc.main` tests move into `tests/support`, and a test checks that `/ready` of a transcription-only service reports only the model state.
- [#432](https://github.com/WhlteAdmln/audiodoc/issues/432) import-linter forbids the transcription engine to import `audiodoc.document_engine`.
- [#413](https://github.com/WhlteAdmln/audiodoc/issues/413) The document pipeline assembles the text from blocks with an explicit stop state and a text renderer, and a temporary adapter runs the existing extractors as block extractors.
- [#414](https://github.com/WhlteAdmln/audiodoc/issues/414) The PDF and DJVU extractors yield page blocks instead of applying the text budget, so a document is no longer reported truncated when only blank pages follow text that fills the limit exactly.
- [#415](https://github.com/WhlteAdmln/audiodoc/issues/415) The DOCX, XLSX, PPTX, ODT, ODS and ODP extractors yield blocks instead of applying the text budget, so a text cut inside a table ends with the last whole row, and XLSX cells lose the spaces around their text like the cells of the other formats.
- [#416](https://github.com/WhlteAdmln/audiodoc/issues/416) The EPUB, FB2, XML, TXT, MD, CSV, HTML and RTF extractors yield blocks instead of applying the text budget, so a CSV cut by the text limit ends with the last whole row and CSV cells lose the spaces around their text.
- [#436](https://github.com/WhlteAdmln/audiodoc/issues/436) The builders, fakes and case tables of the document pipeline tests move into `tests/support`.
- [#438](https://github.com/WhlteAdmln/audiodoc/issues/438) The tests replace a member of a ZIP archive with one `replace_member` helper in `tests/support/document_engine/archive_rewrites.py`.
- [#439](https://github.com/WhlteAdmln/audiodoc/issues/439) The test helpers that patch ZIP records move into `tests/support/document_engine/zip_archives.py` and share one walk over the central directory with named offsets.
- [#417](https://github.com/WhlteAdmln/audiodoc/issues/417) `/process-document` returns its `text` as Markdown with GFM tables, which breaks the contract and raises its version to `2`.
- [#449](https://github.com/WhlteAdmln/audiodoc/issues/449) OCR no longer puts a plain text page label before each frame of a multi-frame image, so only the Markdown renderer marks pages.
- [#418](https://github.com/WhlteAdmln/audiodoc/issues/418) HTML, EPUB and FB2 documents keep their headings, lists, tables and quotations as Markdown, inline elements no longer split a sentence and an HTML page title no longer appears twice.
- [#419](https://github.com/WhlteAdmln/audiodoc/issues/419) DOCX and ODT documents keep their headings and their bulleted and numbered lists, nested by level, as Markdown.
- [#451](https://github.com/WhlteAdmln/audiodoc/issues/451) A list nested in an HTML or EPUB list keeps its own type, so an `ul` inside an `ol` keeps its bullets and an `ol` inside an `ul` its numbers.
- [#420](https://github.com/WhlteAdmln/audiodoc/issues/420) PPTX and ODP slides keep their titles as headings, their bullets as lists nested by level and their speaker notes as quoted notes in Markdown.
- [#421](https://github.com/WhlteAdmln/audiodoc/issues/421) DOCX formulas become LaTeX in the Markdown instead of disappearing, inline between `$` and a display formula between `$$`.

### Fixed

- [#435](https://github.com/WhlteAdmln/audiodoc/issues/435) A deadline that expires during document extraction answers `processing_timeout` instead of `document_rejected` and is no longer logged as an extractor failure.
- [#460](https://github.com/WhlteAdmln/audiodoc/issues/460) A line break inside a heading or a list item becomes a space in the Markdown of every format, and a line break inside a PPTX paragraph becomes a newline instead of a vertical tab.

### Removed

- [#398](https://github.com/WhlteAdmln/audiodoc/issues/398) The router layer test, which always passed since the routers moved into their engines, is removed; the import-linter contracts check the layers.
- [#414](https://github.com/WhlteAdmln/audiodoc/issues/414) The `page_limit` stop reason, which no extractor reports any more, is removed.
- [#415](https://github.com/WhlteAdmln/audiodoc/issues/415) The slide and sheet label messages of the Office and OpenDocument extractors, which the section labels replace, and the `finish_extraction` helper, which nothing calls any more, are removed.
- [#416](https://github.com/WhlteAdmln/audiodoc/issues/416) The temporary adapter of string extractors, the separate block registry and the budget helpers and budget field of the extraction context are removed.
- [#417](https://github.com/WhlteAdmln/audiodoc/issues/417) The plain text renderer `TextRenderer`, which the Markdown renderer replaces, is removed.

## [0.4.0] - 2026-12-05

### Added

- [#204](https://github.com/WhlteAdmln/audiodoc/issues/204) The CI build job starts the service from the installed wheel outside the checkout and checks that `/health` and `/ready` answer.
- [#216](https://github.com/WhlteAdmln/audiodoc/issues/216) Renovate updates the digests of the base images in the Compose build arguments and of the `nginx` image in CI.
- [#208](https://github.com/WhlteAdmln/audiodoc/issues/208) SonarQube Cloud analyzes pull requests and reports its quality gate result in them.
- [#200](https://github.com/WhlteAdmln/audiodoc/issues/200) Property tests check the text budget with any separators, the row cap of `add_rows` and the ZIP size, count and compression limits.
- [#205](https://github.com/WhlteAdmln/audiodoc/issues/205) The Docker CI job starts the service with Compose, waits for the container health check and requests `/health` on the published port.
- [#206](https://github.com/WhlteAdmln/audiodoc/issues/206) A test checks that `install.sh --upgrade` restores the previous `.venv` when the switch to the staged environment fails.
- [#201](https://github.com/WhlteAdmln/audiodoc/issues/201) The architecture document lists the invariants of the request and document pipelines with the test file that checks each of them.
- [#229](https://github.com/WhlteAdmln/audiodoc/issues/229) A test checks that every subclass of `AppError` has a non-empty code and an HTTP error status.
- [#228](https://github.com/WhlteAdmln/audiodoc/issues/228) A test checks that the document pipeline inspects the input, detects the format, validates ZIP containers and extracts the text in this order.
- [#236](https://github.com/WhlteAdmln/audiodoc/issues/236) `WHISPER_LANGUAGE=auto` lets Whisper detect the language of each recording.
- [#245](https://github.com/WhlteAdmln/audiodoc/issues/245) Tests cover vertically merged DOCX cells, text budget cuts in DOCX tables, PPTX slide labels, EPUB, ODT, RTF, HTML and plain text, ODF pictures, invalid and encrypted PDF pages and external XML entities in DOCX, XLSX, PPTX, ODF and EPUB.
- [#272](https://github.com/WhlteAdmln/audiodoc/issues/272) The development principles require every HTTP error response to carry `detail` and `code`, and a new error code to be added to `ErrorCode`, the OpenAPI contract and the API reference.
- [#251](https://github.com/WhlteAdmln/audiodoc/issues/251) The operations guide describes running audiodoc with Docker and Compose and upgrading an installation.

### Changed

- [#351](https://github.com/WhlteAdmln/audiodoc/issues/351) `audiodoc doctor` reports the pinned name and revision of a Whisper model found in the Hugging Face cache instead of an unknown revision.
- [#337](https://github.com/WhlteAdmln/audiodoc/issues/337) `audiodoc run` stops on an invalid `LOG_LEVEL`, `AUDIODOC_HOST` or `AUDIODOC_PORT`, on a missing `--env-file` and on an API key shorter than 16 characters, so an installation that started before can stop starting.
- [#203](https://github.com/WhlteAdmln/audiodoc/issues/203) `audiodoc model download` downloads each model at a pinned revision, records it in the model directory, `audiodoc doctor` reports it, and faster-whisper 1.2 or newer is required.
- [#197](https://github.com/WhlteAdmln/audiodoc/issues/197) The release workflow runs the full CI for the released commit before it builds the release assets.
- [#202](https://github.com/WhlteAdmln/audiodoc/issues/202) The Docker base images are pinned by digest, so the same commit is always built on the same base.
- [#255](https://github.com/WhlteAdmln/audiodoc/issues/255) `audiodoc pair` prints the base URL, the audio key and the document key as labeled values for any client, and only the newest key during a rotation.
- [#199](https://github.com/WhlteAdmln/audiodoc/issues/199) Document extraction records whether the text limit or the page limit stopped it and logs that reason with the format.
- [#243](https://github.com/WhlteAdmln/audiodoc/issues/243) The transcription endpoint, the transcription service and the temporary audio files use the settings passed to `create_app` instead of the process settings.
- [#244](https://github.com/WhlteAdmln/audiodoc/issues/244) Repeated helpers have one implementation each, and the settings proxy, `WorkQueue.waiting` and other production code that only tests used are removed.
- [#246](https://github.com/WhlteAdmln/audiodoc/issues/246) Each document is extracted in a child process that is killed at the deadline and, on Linux, capped at 2 GiB of data memory, so a stuck or oversized parser releases its slot.
- [#247](https://github.com/WhlteAdmln/audiodoc/issues/247) Tesseract and DjVuLibre run without the API keys in their environment and with a bounded stderr, and audio is decoded only from local files in common audio and video containers.
- [#248](https://github.com/WhlteAdmln/audiodoc/issues/248) `/ready` runs the native tool check at most once at a time in its own thread, reuses its result for 30 seconds and answers `503` (`diagnostics_timeout`) when the check takes longer than 10 seconds.
- [#249](https://github.com/WhlteAdmln/audiodoc/issues/249) The ZIP guard accepts up to 10,000 members and Office packages in an `embeddings/` folder, so long presentations and Office files with native charts are no longer rejected.
- [#250](https://github.com/WhlteAdmln/audiodoc/issues/250) The installer, the Docker image and CI install the release dependencies and `build` from hashed locks with `--require-hashes`, and only the publishing job may write packages.
- [#254](https://github.com/WhlteAdmln/audiodoc/issues/254) The contract tests, the upload test client and the response schemas are named after any client of `contract/openapi.json` instead of one bot.
- [#256](https://github.com/WhlteAdmln/audiodoc/issues/256) The deployment examples name the client instead of one bot: `deploy/wireguard-client.conf.example` and the UFW variables `CLIENT_VPN_IP` and `CLIENT_WG_PUBLIC_IP`.
- [#257](https://github.com/WhlteAdmln/audiodoc/issues/257) The documentation describes audiodoc as a standalone HTTP service with a versioned contract, and the bot connection guide becomes the client connection guide `docs/connecting-a-client.md`.
- [#280](https://github.com/WhlteAdmln/audiodoc/issues/280) `transcribe_file` and `process_document` no longer take a work queue; the caller holds the work slot, and `run_in_slot` is removed.
- [#313](https://github.com/WhlteAdmln/audiodoc/issues/313) The diagnostic check names repeated in `system_diagnostics.py` and `doctor.py` and the `.ru.md` suffix in the documentation check are module constants.
- [#314](https://github.com/WhlteAdmln/audiodoc/issues/314) The diagnostic checks, `TextBudget.add` and the `pair` configuration builder are split into helpers that keep the SonarQube complexity and return limits.
- [#315](https://github.com/WhlteAdmln/audiodoc/issues/315) Format detection and the ZIP entry guard are split into helpers that keep the SonarQube complexity and return limits.
- [#316](https://github.com/WhlteAdmln/audiodoc/issues/316) The ODP, DOCX, PDF and PPTX extractors are split into helpers that keep the SonarQube complexity and return limits.
- [#317](https://github.com/WhlteAdmln/audiodoc/issues/317) The test-rules import check and the changelog check are split into helpers that keep the SonarQube complexity and return limits.
- [#318](https://github.com/WhlteAdmln/audiodoc/issues/318) The lock check and the link, section parity and OpenAPI documentation checks are split into helpers that keep the SonarQube complexity and return limits.
- [#319](https://github.com/WhlteAdmln/audiodoc/issues/319) Tests build their inputs before `pytest.raises`, so only the call under test can raise inside it, and the settings tests assert the actual value first.
- [#320](https://github.com/WhlteAdmln/audiodoc/issues/320) The writable directory probe, a test rule check and the `API_VERSION` comment no longer use an empty block, redundant parentheses or a trailing comment.
- [#334](https://github.com/WhlteAdmln/audiodoc/issues/334) Every page of a DjVu text layer gets a page label, as PDF pages do, and DjVu extraction no longer runs `djvutxt`.
- [#344](https://github.com/WhlteAdmln/audiodoc/issues/344) `audiodoc doctor` and `/ready` no longer require `djvutxt`, which DjVu extraction does not run.
- [#370](https://github.com/WhlteAdmln/audiodoc/issues/370) The steps of the CI test job no longer check the `deps` matrix key, which is `lock` in every entry.

### Deprecated

- [#256](https://github.com/WhlteAdmln/audiodoc/issues/256) The UFW example still reads `BOT_VPN_IP` and `BOT_WG_PUBLIC_IP` when the new variables are unset and prints a warning for each.

### Fixed

- [#373](https://github.com/WhlteAdmln/audiodoc/issues/373) The Whisper cache keys of the build and docker CI jobs change when the pinned model revisions change.
- [#366](https://github.com/WhlteAdmln/audiodoc/issues/366) The Whisper cache key of the e2e CI job changes when the pinned model revisions change.
- [#364](https://github.com/WhlteAdmln/audiodoc/issues/364) The operations, contributing, format guide, API, configuration, client and architecture documentation describe the retry advice for `503`, `make build VERSION`, ZIP-based formats, text detection, timeouts, application state and the package layout as they are.
- [#342](https://github.com/WhlteAdmln/audiodoc/issues/342) ODS extraction keeps the cells covered by a merged cell as empty cells, so the cells after a merged cell stay in their columns.
- [#339](https://github.com/WhlteAdmln/audiodoc/issues/339) The operations guide, security checklist, architecture, API, format guide and README describe the user unit, lingering, process and egress checks, table and page limits, document deadline and extractor budget helpers as they are.
- [#338](https://github.com/WhlteAdmln/audiodoc/issues/338) Compose gives `/tmp` room for the uploads in flight and starts no more Whisper threads than its CPU limit, the system unit makes an outside `BACKEND_TEMP_DIR` writable, and `make build` builds the version of `pyproject.toml`.
- [#337](https://github.com/WhlteAdmln/audiodoc/issues/337) Uvicorn log lines get the service format, request ID, secret redaction and `LOG_LEVEL`, `audiodoc config check` validates the same settings as `audiodoc run`, and the upload limit message shows the exact limit.
- [#336](https://github.com/WhlteAdmln/audiodoc/issues/336) `audiodoc doctor` accepts a `.env` file with mode `640`, checks the `.env` file in the working directory when `$AUDIODOC_HOME/.env` does not exist and names `audiodoc doctor --offline` in the offline model failure.
- [#347](https://github.com/WhlteAdmln/audiodoc/issues/347) The OpenAPI contract marks the `file` upload fields as `format: binary`, so it is the same with the locked FastAPI and with FastAPI 0.165.1 or newer.
- [#333](https://github.com/WhlteAdmln/audiodoc/issues/333) TXT, Markdown and CSV files that are not valid UTF-8 are read as windows-1251 instead of turning into replacement characters, and such text without a known extension is detected.
- [#275](https://github.com/WhlteAdmln/audiodoc/issues/275) The API reference says that every HTTP error response of the service carries `detail` and `code`, not only those of the processing endpoints.
- [#260](https://github.com/WhlteAdmln/audiodoc/issues/260) DOCX table extraction takes a vertically merged cell from the row above it, so the extraction time grows linearly with the cells of a table.
- [#277](https://github.com/WhlteAdmln/audiodoc/issues/277) The rendered systemd unit escapes `WorkingDirectory`, `EnvironmentFile` and `ReadWritePaths` the way systemd reads each of them, so a home with a space works and a home that ends with whitespace or a backslash is rejected.
- [#289](https://github.com/WhlteAdmln/audiodoc/issues/289) The Tesseract language check runs `tesseract --list-langs` without the API keys in its environment and with the time and output caps of OCR.
- [#252](https://github.com/WhlteAdmln/audiodoc/issues/252) The contributor, test, release and CLI documentation names the Python version of `make venv`, the published images, the test commands, the `.env` that `audiodoc pair` reads and the undocumented command flags and setting limits.
- [#251](https://github.com/WhlteAdmln/audiodoc/issues/251) The operations guide no longer claims that the system unit downloads the model or takes memory and network limits from `service install`, and the docs say where temporary files go, when the work slot is taken and when a `413` comes early.
- [#239](https://github.com/WhlteAdmln/audiodoc/issues/239) Cut sheets and long DJVU text layers are marked truncated, blank PDF pages skip OCR, DJVU text layers obey the page limit and PPTX group shapes are read.
- [#236](https://github.com/WhlteAdmln/audiodoc/issues/236) An unsupported `WHISPER_LANGUAGE` fails the settings check at startup instead of every transcription, and the value is trimmed and lowercased.
- [#235](https://github.com/WhlteAdmln/audiodoc/issues/235) The ZIP guard checks the size and compression of every member that carries data, whatever its name, and a DOCX table row wider than 256 cells is rejected.
- [#234](https://github.com/WhlteAdmln/audiodoc/issues/234) A request to `/transcribe` or `/process-document` without a valid key is rejected before its body is read, and the requests in flight are bounded by the size of each work queue.
- [#223](https://github.com/WhlteAdmln/audiodoc/issues/223) The project requires and pins `av` 18.1.1 instead of the yanked 18.1.0.
- [#224](https://github.com/WhlteAdmln/audiodoc/issues/224) `make install-dev` installs `uv` and `make lock` runs it from the virtual environment, so no global `uv` is needed.
- [#207](https://github.com/WhlteAdmln/audiodoc/issues/207) An XLSX row ends at its last non-empty cell instead of carrying empty separators up to the column cap.
- [#198](https://github.com/WhlteAdmln/audiodoc/issues/198) The package metadata declares the development status, environment, framework, audience, operating system and topic classifiers.
- [#237](https://github.com/WhlteAdmln/audiodoc/issues/237) The Docker image installs its Python packages into `/opt/venv` instead of the system Python of the base image.
- [#238](https://github.com/WhlteAdmln/audiodoc/issues/238) Corrupt ZIP members and malformed ODF XML end in a client error without printing the document, the text probe accepts a character cut at its boundary and FB2 nesting depth is not bound by the recursion limit.
- [#240](https://github.com/WhlteAdmln/audiodoc/issues/240) The 401, 413 and 422 responses of the processing endpoints carry a `code` like every other error, and the OpenAPI contract lists them.
- [#271](https://github.com/WhlteAdmln/audiodoc/issues/271) The 404, 405 and every other HTTP error response carry a `code` (`not_found`, `method_not_allowed` or `http_error`).
- [#241](https://github.com/WhlteAdmln/audiodoc/issues/241) An unhandled error is logged once, with its request ID and with configured secrets redacted, instead of a second time by the server without either.
- [#242](https://github.com/WhlteAdmln/audiodoc/issues/242) The rendered systemd unit starts the interpreter that installed it, can reach a home under `/home` and a writable model cache, `service install --force` replaces an old backup, and `install.sh --upgrade` refuses to run while the system service is active.
- [#283](https://github.com/WhlteAdmln/audiodoc/issues/283) The EPUB extractor skips the navigation document whatever its file name.
- [#287](https://github.com/WhlteAdmln/audiodoc/issues/287) The OCR timeout cleanup test no longer fails when the fake Tesseract starts after the page timeout.
- [#284](https://github.com/WhlteAdmln/audiodoc/issues/284) An EPUB chapter whose DOCTYPE has an internal subset no longer leaves the rest of the subset or references to its entities in the text.
- [#286](https://github.com/WhlteAdmln/audiodoc/issues/286) When a document extraction child is killed at its deadline, the external programs it has started, such as Tesseract and DjVuLibre, are killed with it.
- [#294](https://github.com/WhlteAdmln/audiodoc/issues/294) The architecture guides call the document deadline, concurrency and text budget fixed limits and name `MAX_WAITING_DOCUMENTS` as the only configurable one.
- [#312](https://github.com/WhlteAdmln/audiodoc/issues/312) Saving an audio upload opens, writes and closes the file outside the event loop, so other requests are served meanwhile.
- [#331](https://github.com/WhlteAdmln/audiodoc/issues/331) ODT, ODP and DOCX text keeps the document order of headings, paragraphs and tables, and EPUB chapters follow the spine.
- [#332](https://github.com/WhlteAdmln/audiodoc/issues/332) ODS extraction expands repeated rows and cells, ODS and PPTX tables add no line for an empty row, and HTML extraction removes navigation.
- [#334](https://github.com/WhlteAdmln/audiodoc/issues/334) A DjVu page without a text layer is recognized by OCR even when other pages have one.
- [#334](https://github.com/WhlteAdmln/audiodoc/issues/334) An OCR page that exceeds its time limit returns `504 processing_timeout`, as a DjVuLibre command does, instead of `400 document_rejected`.
- [#335](https://github.com/WhlteAdmln/audiodoc/issues/335) The service loads the model selected by `WHISPER_MODEL_SIZE` at its pinned revision with one worker per `MAX_CONCURRENT_TRANSCRIPTIONS`, and `audiodoc doctor` checks the cache at that revision; an offline installation that cached `main` needs the pinned revision before it upgrades.
- [#356](https://github.com/WhlteAdmln/audiodoc/issues/356) `make build` runs the `build` module of the project environment instead of the one of the system `python3`.
- [#362](https://github.com/WhlteAdmln/audiodoc/issues/362) `make test-e2e` downloads the `tiny` Whisper model at its pinned revision instead of the latest one.

### Removed

- [#369](https://github.com/WhlteAdmln/audiodoc/issues/369) The `Tests (py3.13, latest)` CI job, which tested dependencies without the lock, is removed, so a release outside the project no longer fails unrelated pull requests.
- [#233](https://github.com/WhlteAdmln/audiodoc/issues/233) `scripts/check_vendored.py` and the rules that kept development files identical with another repository are removed, so this repository changes them on its own.
- [#222](https://github.com/WhlteAdmln/audiodoc/issues/222) `audiodoc model download`, `audiodoc init` and the installer no longer offer the third-party `turbo` and `large-v3-turbo` models; only the Systran models are supported.
- [#253](https://github.com/WhlteAdmln/audiodoc/issues/253) The unused `get_float`, `get_optional_int` and `parse_ids` readers are removed from `audiodoc/env_readers.py`.
- [#350](https://github.com/WhlteAdmln/audiodoc/issues/350) The duplicated test of the Whisper factory arguments is removed from the model holder tests.
- [#363](https://github.com/WhlteAdmln/audiodoc/issues/363) The unused `SUPPORTED_FORMATS` set, which listed rejected legacy Office formats, is removed; `REGISTRY` stays the only list of supported formats.

## [0.3.1] - 2026-11-26

### Added

- [#189](https://github.com/WhlteAdmln/audiodoc/issues/189) `scripts/check_vendored.py` also compares the shared `docs_checks` module `code_paths.py` and its tests.
- [#183](https://github.com/WhlteAdmln/audiodoc/issues/183) `/transcribe` and `/process-document` return a `code` with the missing-model, oversized-upload and unexpected-failure errors as well.
- [#171](https://github.com/WhlteAdmln/audiodoc/issues/171) `make docs-check` reports a path under `audiodoc/`, `scripts/` or `tests/` named in the documentation that does not exist.
- [#170](https://github.com/WhlteAdmln/audiodoc/issues/170) CI installs its system packages from a nightly apt cache and falls back to the network when the cache is missing or does not install.
- [#161](https://github.com/WhlteAdmln/audiodoc/issues/161) `scripts/check_test_rules.py` reports a docstring in a test function.
- [#157](https://github.com/WhlteAdmln/audiodoc/issues/157) `scripts/check_vendored.py` also compares the shared `tests/unit/scripts/docs_checks/test_settings.py`.
- [#118](https://github.com/WhlteAdmln/audiodoc/issues/118) `scripts/check_vendored.py` also compares the shared `docs_checks` modules `links.py`, `markdown.py`, `russian.py` and their tests.
- [#131](https://github.com/WhlteAdmln/audiodoc/issues/131) `scripts/check_vendored.py` has its own shared unit tests in `tests/unit/scripts/test_check_vendored.py`.
- [#130](https://github.com/WhlteAdmln/audiodoc/issues/130) CI reports the number of changed lines of a pull request against the 256-line limit without failing.
- [#129](https://github.com/WhlteAdmln/audiodoc/issues/129) Contributors can read the shared development principles in `docs/development-principles.md` and its Russian twin.

### Changed

- [#163](https://github.com/WhlteAdmln/audiodoc/issues/163) `scripts/check_test_rules.py` applies the one-assert and failure-message rules to every test file, so `tests/strict_test_files.txt` is gone.
- [#119](https://github.com/WhlteAdmln/audiodoc/issues/119) The `latest` CI test job installs the package with its `test` extra without the lock constraint, so it tests the latest allowed dependency versions.
- [#167](https://github.com/WhlteAdmln/audiodoc/issues/167) Ruff sorts the `build` import as third-party even with a leftover `build/` directory.
- [#119](https://github.com/WhlteAdmln/audiodoc/issues/119) The CI test job that installs the package with its `test` extra under the lock is named `package` instead of `latest`.
- [#104](https://github.com/WhlteAdmln/audiodoc/issues/104) Ruff and pylint exempt only test functions from docstrings, and test packages and modules have docstrings.
- [#102](https://github.com/WhlteAdmln/audiodoc/issues/102) Every test has exactly one assert with a failure message, and `scripts/check_test_rules.py` checks all test files in strict mode.
- [#103](https://github.com/WhlteAdmln/audiodoc/issues/103) Unit tests use irregular inputs such as non-ASCII text and binary bytes instead of placeholders like `"abc"` and `"hello"`.
- [#117](https://github.com/WhlteAdmln/audiodoc/issues/117) `WorkQueue` keeps its lifecycle in an explicit open, draining and closed state instead of a flag and an idle event.
- [#105](https://github.com/WhlteAdmln/audiodoc/issues/105) `WorkQueue` drops an unused attribute and its `too-many-instance-attributes` suppression; `Settings` keeps the suppression with an inline reason.
- [#123](https://github.com/WhlteAdmln/audiodoc/issues/123) The `log_safe`, extractor registry and runner tests live in the test files that mirror their modules.
- [#120](https://github.com/WhlteAdmln/audiodoc/issues/120) CI checks for skipped unit, integration and e2e tests with the `test-no-skips`, `test-integration-no-skips` and `test-e2e-no-skips` make targets instead of inline shell.
- [#121](https://github.com/WhlteAdmln/audiodoc/issues/121) The bot contract test loads a fake Whisper model through `loaded_model_holder` instead of patching a private attribute.
- [#122](https://github.com/WhlteAdmln/audiodoc/issues/122) The OCR integration tests share the `PytesseractModule` protocol from `tests/support/tesseract.py`.

### Fixed

- [#180](https://github.com/WhlteAdmln/audiodoc/issues/180) The operations guide, the README installer section and the service unit pointer describe the installer assets, its options and variables, the `503` causes and the system unit print command correctly.
- [#177](https://github.com/WhlteAdmln/audiodoc/issues/177) The guides describe `/ready` as an endpoint without an API key, like `/health`.
- [#190](https://github.com/WhlteAdmln/audiodoc/issues/190) The bot guides name a full work queue and a missing document tool as the causes of `503` instead of an unloaded Whisper model.
- [#182](https://github.com/WhlteAdmln/audiodoc/issues/182) The architecture guides show the real package layout, the format guide runs tests through `make`, and the bot guides explain a `404` as an endpoint path in `AUDIODOC_URL`.
- [#187](https://github.com/WhlteAdmln/audiodoc/issues/187) The configuration reference describes the order in which the process environment, `--env-file` and the two `.env` files are loaded.
- [#179](https://github.com/WhlteAdmln/audiodoc/issues/179) The configuration reference and `.env.example` name `$AUDIODOC_HOME/.env` as the settings file and resolve relative paths under `AUDIODOC_HOME`.
- [#181](https://github.com/WhlteAdmln/audiodoc/issues/181) The security checklist and the integrity baseline check the installed `audiodoc` process and package and link the key rotation procedure.
- [#171](https://github.com/WhlteAdmln/audiodoc/issues/171) The guides name the extractor matrix and the installed `.env` file at their real locations.
- [#174](https://github.com/WhlteAdmln/audiodoc/issues/174) CI reuses the cached `.deb` files whose versions match the current package index instead of installing every list from the network.
- [#148](https://github.com/WhlteAdmln/audiodoc/issues/148) `audiodoc doctor` fails the API keys check for a key with non-ASCII characters, as startup does.
- [#108](https://github.com/WhlteAdmln/audiodoc/issues/108) Startup rejects an API key with non-ASCII characters with a clear error instead of accepting a key that can never authenticate.
- [#112](https://github.com/WhlteAdmln/audiodoc/issues/112) OCR reports Tesseract output that is not valid UTF-8 as a failed page recognition instead of a generic extraction failure.
- [#110](https://github.com/WhlteAdmln/audiodoc/issues/110) CSV extraction reports a cell longer than 131072 characters with its own client message instead of a generic extraction failure.
- [#115](https://github.com/WhlteAdmln/audiodoc/issues/115) Logs redact the secrets of the latest `configure_logging` call instead of keeping those of the first call.
- [#139](https://github.com/WhlteAdmln/audiodoc/issues/139) `audiodoc run` warns about and `audiodoc pair` renders as loopback every spelling of the all-interfaces bind address.
- [#114](https://github.com/WhlteAdmln/audiodoc/issues/114) `audiodoc doctor` warns about every spelling of the all-interfaces bind address, such as `0` or `::0`.
- [#116](https://github.com/WhlteAdmln/audiodoc/issues/116) Logs redact a Telegram token inside a bot API URL or one that ends with `-`.
- [#113](https://github.com/WhlteAdmln/audiodoc/issues/113) OCR reports an image whose header exceeds Pillow's decompression bomb limit as too large.
- [#109](https://github.com/WhlteAdmln/audiodoc/issues/109) CSV extraction only detects `,`, `;`, tab or `|` as the delimiter, so a single-column file is no longer split on a letter.
- [#111](https://github.com/WhlteAdmln/audiodoc/issues/111) XML extraction keeps the text that follows a child element.
- [#107](https://github.com/WhlteAdmln/audiodoc/issues/107) `audiodoc doctor` no longer reports the API port as failed while the service is running.
- [#106](https://github.com/WhlteAdmln/audiodoc/issues/106) `install.sh --upgrade` no longer leaves `.venv.new` paths in the environment, so the service starts after an upgrade.

### Removed

- [#124](https://github.com/WhlteAdmln/audiodoc/issues/124) `ROADMAP.md`; planned work lives in GitHub issues.

## [0.3.0] - 2026-11-24

Deprecated functionality is not supported starting with 0.3.0.

### Added

- pylint with every message enabled, next to ruff and mypy, for the package, the scripts and the tests.
- `AGENTS.md` and `CLAUDE.md` with the rules for LLM agents, and `ROADMAP.md` with the planned work.
- Checks shared with bot-obormot: `check_test_layout.py`, `check_test_rules.py`, `check_changelog.py` and `coverage_gaps.py`.
- [#73](https://github.com/WhlteAdmln/audiodoc/pull/73) `make lock` generates `requirements-lock.txt` with `uv pip compile` and skips releases younger than 14 days.
- [#91](https://github.com/WhlteAdmln/audiodoc/pull/91) `make check` runs every local CI gate.
- [#91](https://github.com/WhlteAdmln/audiodoc/pull/91) The `test` extra holds the test dependencies; the `dev` extra includes it.
- [#86](https://github.com/WhlteAdmln/audiodoc/pull/86) `audiodoc.errors.djvu` and `audiodoc.errors.images` hold the DJVU and OCR errors as public classes.
- [#86](https://github.com/WhlteAdmln/audiodoc/pull/86) `audiodoc.transcription.temp_files.temp_dir()` returns the private audio directory.
- [#66](https://github.com/WhlteAdmln/audiodoc/pull/66) Python 3.14 classifiers and a Python 3.14 CI job.

### Changed

- Python 3.11.5 or newer is required.
- Renovate replaces Dependabot version updates; Dependabot alerts stay enabled.
- CI runs the type, dependency, dead-code and import-contract gates.
- [#88](https://github.com/WhlteAdmln/audiodoc/pull/88) `audiodoc/cli.py` is split into the `audiodoc.cli` package with one module per command.
- [#90](https://github.com/WhlteAdmln/audiodoc/pull/90) `scripts/check_docs.py` is split into `scripts/docs_checks/`.
- [#54](https://github.com/WhlteAdmln/audiodoc/pull/54) `scripts/check_vendored.py` compares only the files that are really shared.
- Stricter lint and fewer ruff ignores; behavior is unchanged.
- [#86](https://github.com/WhlteAdmln/audiodoc/pull/86) Importing `audiodoc.transcription.temp_files` no longer loads the settings.
- [#92](https://github.com/WhlteAdmln/audiodoc/pull/92) Tests follow the general test rules.
- The security tests have one assert with a message per test and cover hostile inputs.

### Fixed

- [#54](https://github.com/WhlteAdmln/audiodoc/pull/54) The installer reads the latest release metadata from GitHub again.
- [#100](https://github.com/WhlteAdmln/audiodoc/pull/100) The source checkout instructions install audiodoc itself, not only its dependencies.

### Removed

- [#66](https://github.com/WhlteAdmln/audiodoc/pull/66) The `WHISPER_API_KEY` and `DOCUMENT_API_KEY` environment variables. Use `AUDIODOC_AUDIO_KEY` and `AUDIODOC_DOCUMENT_KEY`.
- [#66](https://github.com/WhlteAdmln/audiodoc/pull/66) The `app.py` module and the `uvicorn app:app` entry point. Use `audiodoc run`.
- [#66](https://github.com/WhlteAdmln/audiodoc/pull/66) The duplicate modules `audiodoc.common.logging_setup`, `audiodoc.common.log_filters` and `audiodoc.config.env`.
- [#86](https://github.com/WhlteAdmln/audiodoc/pull/86) `TEMP_DIR` and `DEFAULT_TEMP_DIR` in `audiodoc.transcription.temp_files`. Call `temp_dir()` instead.
- [#66](https://github.com/WhlteAdmln/audiodoc/pull/66) The 0.1.x migration in `install.sh` and its CI job.

### Security

- [#75](https://github.com/WhlteAdmln/audiodoc/pull/75) The lock pins `soupsieve` 4.x, which fixes GHSA-mmhr-3c5m-f64f.

## [0.2.0] - 2026-11-12

### Added (CLI, Docker, and API errors)

- [#35](https://github.com/WhlteAdmln/audiodoc/pull/35) Added a command-line interface for application management.
- [#40](https://github.com/WhlteAdmln/audiodoc/pull/40) Added Docker and Docker Compose deployment.
- [#29](https://github.com/WhlteAdmln/audiodoc/pull/29) Added a stable `code` field to API error responses.
- [#39](https://github.com/WhlteAdmln/audiodoc/pull/39) Added CI smoke coverage for release-wheel installation and virtual environment upgrades.
- [#39](https://github.com/WhlteAdmln/audiodoc/pull/39) Added installer tests for HTTP release assets, version changes, and rollback after a failed offline doctor check.

### Changed

- [#34](https://github.com/WhlteAdmln/audiodoc/pull/34) Renamed the Python package and import namespace from `backend` to `audiodoc`.
- [#28](https://github.com/WhlteAdmln/audiodoc/pull/28) Renamed API key settings to `AUDIODOC_AUDIO_KEY` and `AUDIODOC_DOCUMENT_KEY`.
- [#39](https://github.com/WhlteAdmln/audiodoc/pull/39) Replaced the legacy installer interface with verified release-wheel installation and staged `--upgrade`.
- Replaced the `AUDIODOC_INSTALL_DIR` environment variable with `AUDIODOC_HOME`.
- [#45](https://github.com/WhlteAdmln/audiodoc/pull/45) Documented the legacy 0.1.0 directory upgrade path and rollback behavior.

### Deprecated

- [#28](https://github.com/WhlteAdmln/audiodoc/pull/28) Deprecated `WHISPER_API_KEY`; use `AUDIODOC_AUDIO_KEY` instead.
- [#28](https://github.com/WhlteAdmln/audiodoc/pull/28) Deprecated `DOCUMENT_API_KEY`; use `AUDIODOC_DOCUMENT_KEY` instead.
- Deprecated `uvicorn app:app`; use `audiodoc run` instead.

### Removed

- [#39](https://github.com/WhlteAdmln/audiodoc/pull/39) Removed the legacy installer flags `--latest`, `--nightly`, and `--yes`. The installer selects the latest stable release automatically.

## [0.1.0] - 2026-11-06

### Added

- FastAPI service for audio transcription and document text extraction.
- Authenticated transcription and document-processing endpoints.
- Bounded processing queues, readiness checks, and request-ID logging.
- audiodoc deployment examples, bot connection guide, and release installer.

### Fixed

- [#1](https://github.com/WhlteAdmln/audiodoc/pull/1) Document truncation reporting at exact text-budget boundaries and across extractors.
