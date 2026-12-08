# Adding a document format

Keep the detector, extractor registry, limits, tests, and public documentation in sync. Do not change the existing HTTP response fields of the [API contract](api.md#contract-version-and-compatibility).

1. **Register detection.** When the format is detected by its extension, map the extension to the format code in `extension_map` in `audiodoc/document_engine/detection/formats.py`. Add a signature in `signatures.py` when the format has a reliable one. A ZIP-based format is detected by its internal files in `zip_formats.py`: map its `mimetype` member or a member it always contains to the format code there, and add the code to `ZIP_FORMATS` in `audiodoc/document_engine/pipeline.py`, since the ZIP guards run only for the formats listed there. Preserve the detector's ordering and existing image rejection behavior.
2. **Create an extractor.** Add `audiodoc/document_engine/extractors/<name>.py` with a typed public function following the current extractor contract. It matches `BlockExtractor` in `extractors/base.py`: it receives the raw bytes and a `DocumentContext`, yields the blocks of `audiodoc/document_engine/blocks.py` in document order (`Paragraph` for text, `Table` for rows of cells, `Section` for a page, slide, sheet or chapter, `Omission` after a part that a row or column cap left out) and calls `context.deadline.check()` inside potentially long loops. The extractor does not count characters: the assembler applies the text budget and stops pulling blocks when it is full, so read the next part of a document only when the next block is pulled where the parser allows it. Validate containers before passing data to third-party parsers.
3. **Register the extractor.** Import it in `audiodoc/document_engine/extractors/__init__.py` and add its format code to `REGISTRY`. Keep extractors independent of FastAPI, transcription, and settings.
4. **Add a reproducible fixture and tests.** Put document builders in `tests/support/document_engine/builders.py`. Add focused unit tests under `tests/unit/`. Add integration coverage only when an external system program or model is required. Compare the yielded blocks and cover malformed input, caps, and deadline checks where applicable.

   Every key in `REGISTRY` must have exactly one row in `tests/support/document_engine/extractor_matrix.py`; the tests that use the matrix live in `tests/unit/document_engine/`. Each row covers a normal file, an empty file, malformed input, Unicode text (Cyrillic and emoji), and a file that reaches the text limit. The registry/matrix consistency test prevents a new format from being registered without matrix coverage, and `test_registry_contains_all_supported_document_formats` in `tests/unit/document_engine/test_extractors.py` compares the formats of `REGISTRY` with a fixed set of formats, so add the new format code to that set too. Tolerant text formats must convert malformed input without an uncaught exception; structured formats must return a clean `BackendError` without parser details or a traceback.

5. **Update documentation.** Add the format to the supported-format sections in `docs/api.md`, `README.md`, and `README.ru.md`. Explain any required OS package in `docs/operations.md` and add a `/ready` diagnostic when the format depends on a native executable.

Run both test commands before returning the change:

```bash
make test
make test-integration
```
