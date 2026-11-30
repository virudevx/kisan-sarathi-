"""Admin authentication: password hashing, JWT tokens, env bootstrap, and login endpoint."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import secrets

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import AdminUser

router = APIRouter(tags=["admin-auth"])
_bearer_scheme = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=1)


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


def _jwt_secret() -> str:
    return os.getenv("SECRET_KEY", settings.SECRET_KEY)


def create_access_token(admin: AdminUser) -> str:
    """Issue a signed JWT access token for an AdminUser."""
    now = datetime.now(timezone.utc)
    expire_mins = int(os.getenv("JWT_EXPIRE_MINUTES", settings.JWT_EXPIRE_MINUTES))
    payload = {
        "sub": str(admin.id),
        "email": admin.email,
        "role": admin.role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expire_mins)).timestamp()),
    }
    alg = os.getenv("JWT_ALGORITHM", settings.JWT_ALGORITHM)
    return jwt.encode(payload, _jwt_secret(), algorithm=alg)


def ensure_bootstrap_admin(db: Session) -> AdminUser | None:
    """Seed the initial admin user from env variables if no matching email exists."""
    email = os.getenv("ADMIN_BOOTSTRAP_EMAIL", settings.ADMIN_BOOTSTRAP_EMAIL).strip().lower()
    password = os.getenv("ADMIN_BOOTSTRAP_PASSWORD", settings.ADMIN_BOOTSTRAP_PASSWORD)
    if not email or not password:
        return None
    existing = db.scalar(select(AdminUser).where(AdminUser.email == email))
    if existing is not None:
        return existing
    admin = AdminUser(
        email=email,
        password_hash=hash_password(password),
        role="admin",
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def get_current_admin(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AdminUser:
    """Validate Bearer JWT and return the authenticated AdminUser."""
    if creds is None or not creds.credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    alg = os.getenv("JWT_ALGORITHM", settings.JWT_ALGORITHM)
    try:
        payload = jwt.decode(creds.credentials, _jwt_secret(), algorithms=[alg])
        admin_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc

    admin = db.get(AdminUser, admin_id)
    if admin is None:
        raise HTTPException(status_code=401, detail="Admin account not found")
    return admin


@router.post("/api/admin/login")
def admin_login(body: LoginRequest, db: Session = Depends(get_db)) -> dict:
    """Authenticate an admin user and return a Bearer JWT."""
    ensure_bootstrap_admin(db)
    email = body.email.strip().lower()
    admin = db.scalar(select(AdminUser).where(AdminUser.email == email))
    if admin is None or not verify_password(body.password, admin.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(admin)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": admin.id,
            "email": admin.email,
            "role": admin.role,
        },
    }
