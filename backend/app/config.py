"""Application configuration loaded from environment variables and .env files."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for Kisan Saathi backend."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "Kisan Saathi"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    SECRET_KEY: str = "change-me-local-dev-secret-key"

    # Database
    POSTGRES_DB: str = "kisan_saathi"
    POSTGRES_USER: str = "kisan_saathi"
    POSTGRES_PASSWORD: str = "kisan_saathi_dev_pw"
    POSTGRES_HOST: str = "db"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str = (
        "postgresql+psycopg://kisan_saathi:kisan_saathi_dev_pw@db:5432/kisan_saathi"
    )

    # Object storage (MinIO / S3 or local filesystem fallback)
    STORAGE_BACKEND: str = "s3"
    LOCAL_STORAGE_DIR: str = "./local_storage"
    S3_ENDPOINT_URL: str = "http://minio:9000"
    S3_ACCESS_KEY: str = "minio_dev_access"
    S3_SECRET_KEY: str = "minio_dev_secret_pw"
    S3_BUCKET_NAME: str = "kisan-saathi-evidence"
    S3_REGION: str = "ap-south-1"
    S3_USE_SSL: bool = False

    # Provider selectors
    STT_PROVIDER: str = "mock"
    TTS_PROVIDER: str = "mock"
    LLM_PROVIDER: str = "mock"
    VISION_PROVIDER: str = "mock"
    MESSAGING_PROVIDER: str = "mock"
    TELEPHONY_PROVIDER: str = "mock"

    # LLM configuration
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-3-5-sonnet-latest"
    OPENAI_LLM_MODEL: str = "gpt-4o-mini"
    GROQ_LLM_MODEL: str = "llama-3.3-70b-versatile"
    LLM_TIMEOUT_SECONDS: float = 20.0

    # Public channel links (for Dialer tel: and WhatsApp wa.me buttons)
    PUBLIC_CALL_NUMBER: str = ""
    PUBLIC_WHATSAPP_NUMBER: str = ""
    PUBLIC_BASE_URL: str = ""

    # STT configuration
    OPENAI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENAI_STT_MODEL: str = "whisper-1"
    GROQ_STT_MODEL: str = "whisper-large-v3"
    STT_TIMEOUT_SECONDS: float = 8.0

    # WhatsApp / Messaging configuration
    WHATSAPP_VERIFY_TOKEN: str = ""
    WHATSAPP_APP_SECRET: str = ""
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""
    TWILIO_WHATSAPP_NUMBER: str = ""
    TWILIO_WHATSAPP_SANDBOX_JOIN: str = ""

    # Voice / TTS configuration
    SARVAM_API_KEY: str = ""
    VOICE_FILLER_THRESHOLD_SECONDS: float = 2.5

    # Admin auth configuration
    ADMIN_BOOTSTRAP_EMAIL: str = "admin@kisansaathi.local"
    ADMIN_BOOTSTRAP_PASSWORD: str = "change-me-admin-pw"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # Security & rate limiting
    CORS_ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    MAX_REQUEST_BODY_BYTES: int = 16 * 1024 * 1024
    RATE_LIMIT_PER_MINUTE: int = 30

    # Config directory
    CONFIG_DIR: str = "../config"


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()


settings = get_settings()
