"""Object storage (MinIO/S3) with optional signed local-filesystem fallback for non-Docker dev."""

import hashlib
import hmac
import os
from pathlib import Path
import time
from urllib.parse import quote

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from app.config import settings


def _storage_backend() -> str:
    return os.getenv("STORAGE_BACKEND", settings.STORAGE_BACKEND).strip().lower()


def _local_storage_dir() -> Path:
    raw = os.getenv("LOCAL_STORAGE_DIR", settings.LOCAL_STORAGE_DIR)
    return Path(raw).resolve()


def _safe_local_path(storage_key: str) -> Path:
    base = _local_storage_dir()
    base.mkdir(parents=True, exist_ok=True)
    target = (base / storage_key.lstrip("/")).resolve()
    if base not in target.parents and target != base:
        raise ValueError("Invalid storage key path")
    return target


def sign_local_token(storage_key: str, expires_at: int) -> str:
    secret = os.getenv("SECRET_KEY", settings.SECRET_KEY).encode("utf-8")
    msg = f"{storage_key}:{expires_at}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def verify_local_token(storage_key: str, expires_at: int, signature: str) -> bool:
    if int(time.time()) > expires_at:
        return False
    expected = sign_local_token(storage_key, expires_at)
    return hmac.compare_digest(expected, signature)


def get_s3_client():
    """Create a boto3 S3 client configured for MinIO or AWS S3."""
    return boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL or None,
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        use_ssl=settings.S3_USE_SSL,
        config=BotoConfig(
            signature_version="s3v4",
            connect_timeout=2,
            read_timeout=3,
            retries={"max_attempts": 1},
        ),
    )


def ensure_bucket_exists(client=None) -> None:
    """Create the configured evidence bucket if it does not yet exist."""
    if _storage_backend() == "local":
        _local_storage_dir().mkdir(parents=True, exist_ok=True)
        return
    s3 = client or get_s3_client()
    try:
        s3.head_bucket(Bucket=settings.S3_BUCKET_NAME)
    except ClientError as exc:
        error_code = str(exc.response.get("Error", {}).get("Code", ""))
        if error_code in {"404", "NoSuchBucket", "NotFound"}:
            s3.create_bucket(Bucket=settings.S3_BUCKET_NAME)
        else:
            raise


def check_storage_health() -> str:
    """Verify object storage (or local storage dir) reachability."""
    if _storage_backend() == "local":
        try:
            d = _local_storage_dir()
            d.mkdir(parents=True, exist_ok=True)
            probe = d / ".healthcheck"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return "ok"
        except Exception as exc:  # pragma: no cover
            return f"error: {type(exc).__name__}"

    try:
        s3 = get_s3_client()
        ensure_bucket_exists(s3)
        return "ok"
    except Exception as exc:  # pragma: no cover - surfaced in health payload
        return f"error: {type(exc).__name__}"


def upload_bytes(storage_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    """Upload bytes to S3/MinIO or local private storage and return the storage key."""
    if _storage_backend() == "local":
        dest = _safe_local_path(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return storage_key

    s3 = get_s3_client()
    ensure_bucket_exists(s3)
    s3.put_object(
        Bucket=settings.S3_BUCKET_NAME,
        Key=storage_key,
        Body=data,
        ContentType=content_type,
    )
    return storage_key


def read_local_bytes(storage_key: str) -> bytes:
    """Read stored bytes from local fallback directory."""
    target = _safe_local_path(storage_key)
    if not target.exists():
        raise FileNotFoundError(storage_key)
    return target.read_bytes()


def generate_signed_url(storage_key: str, expires_in: int = 3600) -> str:
    """Generate a pre-signed GET URL for private evidence access."""
    if _storage_backend() == "local":
        exp = int(time.time()) + expires_in
        sig = sign_local_token(storage_key, exp)
        return f"/api/evidence/local?key={quote(storage_key)}&exp={exp}&sig={sig}"

    s3 = get_s3_client()
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.S3_BUCKET_NAME, "Key": storage_key},
        ExpiresIn=expires_in,
    )
