# Document engine

The document engine extracts the text of a document upload, with OCR for scanned pages. It lives in `audiodoc/document_engine/` and depends only on itself, the engine-neutral kernel `audiodoc/core/` and the third-party packages listed below, so it can move into its own project. The application in `audiodoc/main.py` builds it from the settings, starts and stops it and mounts its router.

## Public interface

- `DocumentEngine` (`audiodoc/document_engine/engine.py`) takes a `DocumentConfig` and owns the work queue (`queue`), the queue that bounds the requests in flight (`uploads`) and the cached native tool check (`probe`). `startup()` opens the work queue; `shutdown()` rejects new work and waits for the admitted work. `readiness()` returns whether Tesseract and DjVuLibre are installed and which Tesseract languages are available.
- `router` (`audiodoc/document_engine/http/router.py`) serves `POST /process-document` with the response schema `DocumentResponse` (`audiodoc/document_engine/http/schemas.py`). Its dependencies in `audiodoc/document_engine/http/dependencies.py` read the engine from `app.state.document_engine`, so the application stores the engine there before it mounts the router.
- `process_document()` and `process_document_sync()` (`audiodoc/document_engine/runner.py` and `audiodoc/document_engine/pipeline.py`) take the bytes, the file name and an optional text limit and return the format, the text, its length and whether the text was cut. `process_document()` runs the synchronous pipeline in a child process with a deadline and a memory cap.
- `check_native_tools()`, `native_checks()` and `native_install_commands()` (`audiodoc/document_engine/diagnostics.py`) return the native tool status, the diagnostic checks of `audiodoc doctor` and the package manager commands that install the missing tools.
- `REGISTRY` (`audiodoc/document_engine/extractors/__init__.py`) maps each supported format to its block extractor; [Adding a format](adding-a-format.md) describes how to extend it.

## Extraction pipeline

An extractor turns the document bytes into blocks (`audiodoc/document_engine/blocks.py`): headings, paragraphs, lists, tables, sections (page, slide, sheet, chapter, file), notes, quotes, formulas and omissions, which report a text, row or column cap and show nothing. `Assembler` (`audiodoc/document_engine/assembler.py`) pulls the blocks one by one, checks the deadline between them, renders each into fragments with `MarkdownRenderer` (`audiodoc/document_engine/rendering/markdown.py`), counts the characters with `TextBudget` and stops at the first fragment that does not fit; a paragraph is cut at the last character that fits, while a table header with its delimiter row and each table row are whole fragments, so a table ends at the last row that fits. The output is CommonMark with GFM tables, as `docs/api.md` describes, and the renderer keeps a heading, a list item and a table cell on one line, each line break a space. It returns the text and the `StopReason`. The PDF and DJVU extractors yield a page section and a paragraph for each page with text and read a page only when the assembler asks for more blocks, so a page that fills the budget exactly is followed by at most one more page with text that is read. The DOCX, XLSX, PPTX, ODT, ODS and ODP extractors yield a paragraph for each paragraph with text, a table for each table and sheet, a section for each slide and sheet, and an omission after the table of a sheet that a row or column cap cut; a table is built whole before the assembler reads its rows. The DOCX extractor yields a paragraph with the `Title` style as a first-level heading and one with a `Heading 1`–`Heading 9` style or an outline level as a heading of that level, up to level six, and turns consecutive numbered paragraphs (`w:numPr`) into lists nested by their level (`w:ilvl`, up to the ninth), each bulleted when the number format of its level is `bullet` or `none` and ordered otherwise, where a level that the list redefines in `w:lvlOverride` takes its own format and an abstract list linked to a numbering style (`w:numStyleLink`) takes the levels of the list that style numbers; styles inherit the outline level and numbering of the styles they are based on, a paragraph without text does not end a list, and a paragraph whose list or level the numbering part does not define stays a paragraph. The DOCX extractor converts Office Math to LaTeX with `audiodoc/document_engine/extractors/omml.py`: an inline formula (`m:oMath`) stays in the text of its paragraph between dollar signs, each line of a display formula (`m:oMathPara`) becomes a formula that splits the text of its paragraph around it, and a construct the converter does not know keeps its text without its structure; in a table cell, which keeps to one line, a display formula stays in the text of the cell between double dollar signs. The ODT extractor yields a `text:h` as a heading of its outline level, up to level six, and a `text:list` as a list, ordered when its list style numbers the level and bulleted otherwise, where a nested list without a style of its own takes the style of the list around it, the paragraphs of an item are joined by spaces and a list nested deeper than `MAX_LIST_DEPTH` becomes one item with its whole text. The PPTX extractor yields a title placeholder as a second-level heading, the paragraphs of a body or content placeholder as a bulleted list nested by their level (`a:pPr/@lvl`, up to the ninth), the text of any other shape as one paragraph and the speaker notes after the shapes of their slide as a note. The ODP extractor yields a frame of the `title` presentation class as a second-level heading, a `text:list` of an `outline` frame as a list typed like an ODT list, the speaker notes (`presentation:notes`) as a note and every other heading or paragraph with text as a paragraph. The PPTX extractor turns the vertical tab that python-pptx gives a line break inside a paragraph into a newline; a slide title joins its lines with spaces, and a note has one line for each paragraph with text. DOCX and PPTX nest their leveled paragraphs with `audiodoc/document_engine/extractors/lists.py`, and ODT and ODP read `text:list` with `audiodoc/document_engine/extractors/odf/lists.py`. The HTML extractor and the EPUB extractor, which yields a chapter section without a label before each chapter with text, share one walk over the bs4 tree: `h1`–`h6` become headings, `p` and `pre` paragraphs, `blockquote` a quote, `ul` and `ol` lists, where each nested list keeps its own type and a list nested deeper than `MAX_LIST_DEPTH` becomes one item with its whole text, and `table` a table with its row of `th` cells first; text outside these elements becomes a paragraph, inline elements stay inside their sentence, a link keeps its text without its address, and scripts, styles, navigation and the head are left out. An HTML page starts with its `<title>` as a first-level heading only when its body has no `h1`, while the title of an EPUB chapter is ignored. The FB2 extractor yields the book title from the title info as a first-level heading, a body title as a first-level heading and a section title as a heading one level below its parent, up to level six, an epigraph or a citation as a quote, a paragraph, subtitle, verse, author or date as a paragraph and a table as a table; the XML extractor yields a paragraph for each text node, the TXT, MD and RTF extractors one paragraph with the whole text, and the CSV extractor one table of the rows with text, each cell stripped; the CSV table is also built whole before the assembler reads its rows.

## Config

`DocumentConfig` (`audiodoc/document_engine/config.py`) is a frozen dataclass; `Settings.document()` builds it from the environment. The engine reads no environment variable itself.

| Field | Setting |
| --- | --- |
| `max_waiting` | `MAX_WAITING_DOCUMENTS` |
| `key` | `AUDIODOC_DOCUMENT_KEY` |

The defaults and the allowed values are in [Configuration](configuration.md).

## Errors and codes

The engine raises subclasses of `AppError` (`audiodoc/core/errors.py`); the error handlers turn each into `{"detail": ..., "code": ...}` with its status. The errors are in `audiodoc/document_engine/errors/` and their public messages in `audiodoc/document_engine/messages.py`. A subclass keeps the code of its base and sends its own message.

| Error | Code | Status |
| --- | --- | ---: |
| `DocumentRejectedError` and its subclasses for empty, corrupt, image and DjVu problems | `document_rejected` | 400 |
| `UnsupportedFormatError` | `unsupported_format` | 400 |
| `ProcessingTimeoutError` and its OCR and DjVu subclasses | `processing_timeout` | 504 |
| `DependencyMissingError` | `dependency_missing` | 503 |
| `DiagnosticsTimeoutError`, raised by `readiness()` | `diagnostics_timeout` | 503 |

The kernel adds `unauthorized`, `server_busy`, `engine_disabled`, `payload_too_large`, `invalid_request` and `internal_error`; [HTTP API](api.md#machine-readable-error-codes) describes every code.

## Limits

The limits are constants in `audiodoc/document_engine/limits.py`, not settings: the upload size, the page count, the extracted text length, the table and ZIP archive bounds, the processing, OCR page and subprocess timeouts, the two concurrent documents, the memory of the extraction child process (enforced on Linux) and the image and DjVu page size. A request beyond the two running and `max_waiting` waiting documents gets `server_busy` before its body is read.

## Third-party dependencies

- `pymupdf` reads PDF; `docx`, `openpyxl` and `pptx` read Office files; `ebooklib` reads EPUB; `bs4` reads HTML and EPUB; `odf` reads OpenDocument; `striprtf` reads RTF.
- `pytesseract` and `PIL` run OCR on scanned pages; the engine imports `pytesseract` with `importlib` when it needs it.
- `defusedxml` parses XML safely, and `psutil` stops the extraction child process and its children.
- `fastapi` and `pydantic` serve the router and its schema.
- The native tools `tesseract`, `djvused` and `ddjvu` are found on `PATH` at run time.

## Boundaries

The import-linter contract "Document engine has no forbidden dependencies" in `pyproject.toml` forbids imports of `audiodoc.api`, `audiodoc.main`, `audiodoc.transcription_engine`, `audiodoc.config`, `audiodoc.env_readers`, `audiodoc.cli`, `audiodoc.doctor` and `audiodoc.system_diagnostics`, and of the audio libraries `faster_whisper`, `av`, `ctranslate2` and `numpy`. import-linter sees only `import` statements, not `importlib.import_module()` calls. `make test-document-engine` runs the tests of the engine without the other engine or the application.

## Kernel modules an extracted engine copies

- `audiodoc/core/deadline.py`, `audiodoc/core/diagnostics.py`, `audiodoc/core/errors.py`, `audiodoc/core/keys.py`, `audiodoc/core/messages.py`, `audiodoc/core/validation.py` and `audiodoc/core/work_queue.py`.
- `audiodoc/core/http/admission.py`, `audiodoc/core/http/limited_upload.py` and `audiodoc/core/http/schemas.py`.
- `audiodoc/core/http/error_handlers.py` and `audiodoc/core/http/asgi.py`, which the application that serves the router registers with `register_error_handlers()`.
