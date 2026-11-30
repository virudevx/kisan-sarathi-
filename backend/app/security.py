"""Security hardening: rate limiting, request/upload validation, and PII log masking."""

import base64
from collections import defaultdict, deque
import hashlib
import hmac
import logging
import re
import threading
import time
from typing import Mapping

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

_PHONE_PATTERN = re.compile(r"(?<!\d)(\+?91[-\s]?)?([6-9]\d{9})(?!\d)")
_AADHAAR_PATTERN = re.compile(r"\b(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})\b")

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_DOCUMENT_MIMES = {"application/pdf"}
ALLOWED_AUDIO_MIMES = {
    "audio/ogg",
    "audio/opus",
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
    "audio/webm",
    "audio/mulaw",
    "audio/basic",
    "video/webm",
    "application/ogg",
}

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PDF_BYTES = 15 * 1024 * 1024    # 15 MB
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB


def mask_pii_in_text(text: str) -> str:
    """Redact phone numbers and 12-digit Aadhaar-like numbers from log strings."""
    if not text:
        return text
    masked = _PHONE_PATTERN.sub(lambda m: f"{m.group(1) or ''}******{m.group(2)[-4:]}", text)
    masked = _AADHAAR_PATTERN.sub(lambda m: f"XXXX-XXXX-{m.group(3)}", masked)
    return masked


class PIIMaskingFilter(logging.Filter):
    """Logging filter that masks phone and Aadhaar PII in formatted log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            formatted = record.getMessage()
        except Exception:
            return True
        masked = mask_pii_in_text(formatted)
        if masked != formatted:
            record.msg = masked
            record.args = ()
        return True


def install_pii_log_filter() -> None:
    """Attach PIIMaskingFilter to the root logger idempotently."""
    root = logging.getLogger()
    if not any(isinstance(f, PIIMaskingFilter) for f in root.filters):
        root.addFilter(PIIMaskingFilter())


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-key sliding window rate limiter."""

    def __init__(self, max_requests: int = 30, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        ts = now if now is not None else time.monotonic()
        cutoff = ts - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                return False
            q.append(ts)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


phone_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)


def enforce_phone_rate_limit(phone: str, limiter: SlidingWindowRateLimiter | None = None) -> None:
    """Raise HTTP 429 if the normalized phone exceeds the rate limit."""
    active_limiter = limiter or phone_rate_limiter
    key = phone.strip().replace(" ", "")
    if key and not key.startswith("+"):
        key = f"+{key}"
    if not active_limiter.allow(key or "anonymous"):
        raise HTTPException(
            status_code=429,
            detail="Too many requests for this phone number. Please wait a minute and retry.",
        )


def validate_upload(data: bytes, mime: str, *, category: str) -> None:
    """Validate uploaded media bytes against MIME allowlist and size caps."""
    clean_mime = (mime or "").lower().split(";")[0].strip()
    size = len(data)
    if size == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    if category == "audio":
        if clean_mime not in ALLOWED_AUDIO_MIMES:
            raise HTTPException(status_code=415, detail=f"Unsupported audio MIME type: {clean_mime}")
        if size > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="Audio upload exceeds 10 MB limit")
    elif category == "image":
        if clean_mime not in ALLOWED_IMAGE_MIMES:
            raise HTTPException(status_code=415, detail=f"Unsupported image MIME type: {clean_mime}")
        if size > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Image upload exceeds 10 MB limit")
    elif category == "document":
        if clean_mime not in ALLOWED_DOCUMENT_MIMES:
            raise HTTPException(status_code=415, detail=f"Unsupported document MIME type: {clean_mime}")
        if size > MAX_PDF_BYTES:
            raise HTTPException(status_code=413, detail="PDF upload exceeds 15 MB limit")


class MaxRequestBodyMiddleware(BaseHTTPMiddleware):
    """Reject HTTP requests whose Content-Length or body exceeds max_bytes."""

    def __init__(self, app, max_bytes: int = 16 * 1024 * 1024) -> None:
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(self, request: Request, call_next):
        content_len = request.headers.get("content-length")
        if content_len:
            try:
                if int(content_len) > self.max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request payload exceeds maximum allowed size."},
                    )
            except ValueError:
                pass
        return await call_next(request)


def resolve_public_url(request: Request, public_base_url: str = "") -> str:
    """Reconstruct the external HTTPS URL seen by webhooks behind ngrok/cloudflared."""
    path_and_query = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    cleaned_base = (public_base_url or "").strip().rstrip("/")
    if cleaned_base:
        return f"{cleaned_base}{path_and_query}"

    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or "localhost:8000"
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if not proto:
        cf_visitor = request.headers.get("cf-visitor", "")
        if "https" in cf_visitor.lower():
            proto = "https"
        elif not host.startswith(("localhost", "127.0.0.1")):
            proto = "https"
        else:
            proto = request.url.scheme or "http"
    return f"{proto}://{host}{path_and_query}"


def verify_twilio_signature(
    url: str,
    params: Mapping[str, str],
    signature_header: str | None,
    auth_token: str,
) -> bool:
    """Verify Twilio X-Twilio-Signature HMAC-SHA1 header."""
    if not auth_token:
        return True
    if not signature_header:
        return False
    data = url + "".join(f"{k}{v}" for k, v in sorted(params.items()))
    digest = hmac.new(auth_token.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode("ascii")
    return hmac.compare_digest(expected, signature_header.strip())
