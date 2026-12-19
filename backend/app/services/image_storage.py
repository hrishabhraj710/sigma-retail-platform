import base64
import binascii
import re
import uuid
from typing import Tuple

import httpx

from app.core.config import get_settings

_DATA_URL_RE = re.compile(r"^data:(image/(?:jpeg|jpg|png|webp));base64,(.+)$", re.IGNORECASE | re.DOTALL)
_MAX_DECODED_BYTES = 2 * 1024 * 1024


def parse_image_data_url(value: str) -> Tuple[bytes, str]:
    match = _DATA_URL_RE.match((value or "").strip())
    if not match:
        raise ValueError("Use a JPEG, PNG, or WebP image.")
    content_type = match.group(1).lower()
    if content_type == "image/jpg":
        content_type = "image/jpeg"
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Invalid image data.")
    if not raw or len(raw) > _MAX_DECODED_BYTES:
        raise ValueError("Image must be between 1 byte and 2 MiB after compression.")
    magic_ok = (
        (content_type == "image/jpeg" and raw[:3] == b"\xff\xd8\xff")
        or (content_type == "image/png" and raw[:8] == b"\x89PNG\r\n\x1a\n")
        or (content_type == "image/webp" and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
    )
    if not magic_ok:
        raise ValueError("Image content does not match its declared format.")
    return raw, content_type


def _validate_storage_path(path: str) -> str:
    """Allow only internally generated UUID-based object keys.

    Both buckets are private and accessed with a server-side key, so a malformed
    or injected path must never be sent to Supabase Storage.
    """
    value = (path or "").strip()
    parts = value.split("/")
    if len(parts) != 3:
        raise RuntimeError("Invalid image storage path.")
    stem, separator, extension = parts[-1].rpartition(".")
    if not separator or extension not in ("jpg", "png", "webp"):
        raise RuntimeError("Invalid image storage path.")
    identifiers = parts[:-1]
    if parts[0] == "shared":
        identifiers = parts[1:-1]
        if len(identifiers) != 1:
            raise RuntimeError("Invalid image storage path.")
    elif len(identifiers) != 2:
        raise RuntimeError("Invalid image storage path.")
    try:
        for identifier in [*identifiers, stem]:
            uuid.UUID(identifier)
    except (ValueError, AttributeError, TypeError):
        raise RuntimeError("Invalid image storage path.")
    return value


def storage_enabled() -> bool:
    s = get_settings()
    return bool(s.SUPABASE_URL and s.SUPABASE_SERVICE_ROLE_KEY)


def _headers(content_type: str | None = None) -> dict[str, str]:
    s = get_settings()
    headers = {
        "apikey": s.SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {s.SUPABASE_SERVICE_ROLE_KEY}",
    }
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def upload_image(path: str, content: bytes, content_type: str, *, shared: bool = False) -> str:
    s = get_settings()
    if not storage_enabled():
        raise RuntimeError("Product photo storage is not configured. Set Supabase Storage server-side variables.")
    bucket = s.SUPABASE_SHARED_BUCKET if shared else s.SUPABASE_RETAIL_BUCKET
    safe_path = _validate_storage_path(path)
    url = f"{s.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{safe_path.lstrip('/')}"
    response = httpx.post(
        url,
        headers=_headers(content_type),
        params={"x-upsert": "true"},
        content=content,
        timeout=20.0,
    )
    if response.status_code not in (200, 201):
        raise RuntimeError(f"Image upload failed (Supabase returned HTTP {response.status_code}).")
    return path


def download_image(path: str, *, shared: bool = False) -> Tuple[bytes, str]:
    s = get_settings()
    if not storage_enabled():
        raise RuntimeError("Product photo storage is not configured. Set Supabase Storage server-side variables.")
    bucket = s.SUPABASE_SHARED_BUCKET if shared else s.SUPABASE_RETAIL_BUCKET
    safe_path = _validate_storage_path(path)
    url = f"{s.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{safe_path.lstrip('/')}"
    response = httpx.get(url, headers=_headers(), timeout=20.0)
    if response.status_code != 200:
        raise RuntimeError("Stored image could not be loaded.")
    content_type = response.headers.get("content-type", "image/jpeg").split(";")[0].strip()
    if content_type not in ("image/jpeg", "image/png", "image/webp"):
        content_type = "image/jpeg"
    return response.content, content_type
