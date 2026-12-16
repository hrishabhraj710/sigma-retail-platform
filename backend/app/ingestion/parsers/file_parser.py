import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

import openpyxl


ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
ALLOWED_CSV_MIMES = {
    "text/csv",
    "application/csv",
    "text/plain",
    "application/vnd.ms-excel",
    "application/octet-stream",
}
ALLOWED_XLSX_MIMES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/octet-stream",
    "application/zip",
}


class FileParseError(ValueError):
    pass


@dataclass
class ParsedTable:
    file_type: str
    file_sha256: str
    file_size_bytes: int
    headers: List[str]
    rows: List[Dict[str, Any]]


def _validate_and_detect_type(
    filename: str, content_type: str | None, data: bytes, max_size_bytes: int
) -> str:
    if not filename:
        raise FileParseError("Filename is required.")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise FileParseError(f"Unsupported file extension '{ext}'. Only CSV and XLSX are allowed.")

    if len(data) == 0:
        raise FileParseError("Uploaded file is empty.")
    if len(data) > max_size_bytes:
        raise FileParseError(
            f"File exceeds maximum allowed size of {max_size_bytes // (1024 * 1024)} MiB."
        )

    mime = (content_type or "").split(";")[0].strip().lower()
    if ext == ".xlsx":
        if not data.startswith(b"PK\x03\x04"):
            raise FileParseError("File content does not match a valid XLSX (ZIP) archive.")
        if mime and mime not in ALLOWED_XLSX_MIMES:
            raise FileParseError(f"Unsupported MIME type '{mime}' for XLSX upload.")
        return "xlsx"

    # CSV validation: reject binary signatures (e.g., ZIP/PDF/EXE)
    if data.startswith(b"PK\x03\x04") or data.startswith(b"%PDF") or b"\x00" in data[:4096]:
        raise FileParseError("File content appears binary and is not a valid CSV.")
    if mime and mime not in ALLOWED_CSV_MIMES:
        raise FileParseError(f"Unsupported MIME type '{mime}' for CSV upload.")
    return "csv"


def _clean_cell(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def parse_retail_file(
    *,
    filename: str,
    content_type: str | None,
    data: bytes,
    max_size_bytes: int,
    max_rows: int,
) -> ParsedTable:
    file_type = _validate_and_detect_type(filename, content_type, data, max_size_bytes)
    sha256 = hashlib.sha256(data).hexdigest()

    if file_type == "csv":
        text: str | None = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise FileParseError("Unable to decode CSV file as UTF-8 or Latin-1.")

        reader = csv.reader(io.StringIO(text))
        try:
            raw_headers = next(reader)
        except StopIteration:
            raise FileParseError("CSV file contains no header row.")

        headers = [_clean_cell(h) for h in raw_headers]
        if not any(headers):
            raise FileParseError("CSV header row is empty.")

        # Ensure unique header names if blank or duplicated
        seen: Dict[str, int] = {}
        norm_headers: List[str] = []
        for idx, h in enumerate(headers):
            base = h or f"column_{idx + 1}"
            count = seen.get(base, 0) + 1
            seen[base] = count
            norm_headers.append(base if count == 1 else f"{base}_{count}")

        rows: List[Dict[str, Any]] = []
        for row in reader:
            if not any(_clean_cell(c) for c in row):
                continue
            if len(rows) >= max_rows:
                raise FileParseError(f"File exceeds maximum allowed row limit ({max_rows}).")
            row_dict = {
                norm_headers[i]: _clean_cell(row[i]) if i < len(row) else ""
                for i in range(len(norm_headers))
            }
            rows.append(row_dict)

        return ParsedTable(
            file_type="csv",
            file_sha256=sha256,
            file_size_bytes=len(data),
            headers=norm_headers,
            rows=rows,
        )

    # XLSX safe parsing
    try:
        wb = openpyxl.load_workbook(
            io.BytesIO(data),
            read_only=True,
            data_only=True,
        )
    except Exception as exc:
        raise FileParseError(f"Malformed XLSX workbook: {exc}") from exc

    try:
        ws = wb.active
        if ws is None:
            raise FileParseError("XLSX workbook has no active worksheet.")
        row_iter = ws.iter_rows(values_only=True)
        try:
            raw_headers = next(row_iter)
        except StopIteration:
            raise FileParseError("XLSX worksheet is empty.")

        headers = [_clean_cell(h) for h in raw_headers]
        if not any(headers):
            raise FileParseError("XLSX header row is empty.")

        seen = {}
        norm_headers = []
        for idx, h in enumerate(headers):
            base = h or f"column_{idx + 1}"
            count = seen.get(base, 0) + 1
            seen[base] = count
            norm_headers.append(base if count == 1 else f"{base}_{count}")

        rows = []
        for row in row_iter:
            if not any(_clean_cell(c) for c in row):
                continue
            if len(rows) >= max_rows:
                raise FileParseError(f"File exceeds maximum allowed row limit ({max_rows}).")
            row_dict = {
                norm_headers[i]: _clean_cell(row[i]) if i < len(row) else ""
                for i in range(len(norm_headers))
            }
            rows.append(row_dict)
    finally:
        wb.close()

    return ParsedTable(
        file_type="xlsx",
        file_sha256=sha256,
        file_size_bytes=len(data),
        headers=norm_headers,
        rows=rows,
    )
