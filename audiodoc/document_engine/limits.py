# Copyright (c) 2026 Nikolai Zelensky
"""Central limits for document uploads, extraction, tables, OCR, and tools."""

# Input documents
MAX_DOCUMENT_SIZE = 50 * 1024 * 1024
MAX_DOCUMENT_PAGES = 500

# Extraction output
MAX_EXTRACTED_TEXT_LENGTH = 2_000_000
MAX_LIST_DEPTH = 16

# Tabular formats and document tables: protection against oversized and sparse ranges
MAX_SHEET_ROWS = 100_000
MAX_SHEET_COLUMNS = 256
MAX_TABLE_ROW_CELLS = 256

# ZIP archives: DOCX, XLSX, PPTX, EPUB, ODT, ODS, ODP
MAX_ARCHIVE_FILES = 10_000
MAX_ARCHIVE_UNPACKED_SIZE = 200 * 1024 * 1024
MAX_ARCHIVE_FILE_SIZE = 50 * 1024 * 1024
MAX_ARCHIVE_COMPRESSION_RATIO = 100

# Processing time
DOCUMENT_PROCESSING_TIMEOUT = 180
OCR_PAGE_TIMEOUT = 60
SUBPROCESS_TIMEOUT = 60

# Concurrent processing
MAX_CONCURRENT_DOCUMENTS = 2

# Memory: data memory of the child process that extracts one document (Linux)
MAX_DOCUMENT_MEMORY = 2 * 1024 * 1024 * 1024

# File reading
READ_CHUNK_SIZE = 1024 * 1024

# OCR
MAX_IMAGE_PIXELS = 40_000_000
PDF_OCR_DPI = 200
PDF_OCR_MIN_DPI = 30
MAX_DJVU_PAGE_BYTES = 100 * 1024 * 1024
DJVU_RENDER_MAX_SIZE = 3500
