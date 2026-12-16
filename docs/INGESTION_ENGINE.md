# SIGMA — Retail Data Ingestion Engine

## Supported Formats & Security
- **Formats:** `.csv` (UTF-8/Latin-1, binary-signature rejection) and `.xlsx` (ZIP `PK\x03\x04` check, `openpyxl` `read_only=True, data_only=True`).
- **Limits:** Configurable `MAX_UPLOAD_SIZE_BYTES` (default 10 MiB) and `MAX_IMPORT_ROWS` (default 50,000).
- **CSV Export Safety:** Formula-injection prefixes (`=`, `+`, `-`, `@`) are neutralized on CSV error report export.

## Lifecycle
1. **Upload (`POST /imports`)**: Stores raw bytes + SHA-256, parses headers/rows into `import_staged_rows`, auto-suggests canonical mapping.
2. **Preview (`GET /imports/{id}/preview`)**: Returns up to 50 rows, detected headers, canonical schema, and current mapping.
3. **Validate (`POST /imports/{id}/validate`)**: Checks mandatory mappings, missing values, types, dates, negative quantities, invalid prices, unrecognised UOMs, unknown outlets, unknown SKUs/barcodes, and intra-file + DB duplicates. Classifies each row as `valid`, `warning`, `error`, or `duplicate`.
4. **Confirm (`POST /imports/{id}/confirm`)**: Atomically persists `valid` + `warning` rows inside a nested DB transaction with rollback on integrity errors, enforcing deterministic idempotency keys.
5. **Errors (`GET /imports/{id}/errors?format=csv`)**: Streams downloadable CSV error report.
