"""Tests for application configuration and environment variable templates."""

from pathlib import Path

from app.config import Settings


def test_default_providers_are_mock() -> None:
    s = Settings(_env_file=None)
    assert s.STT_PROVIDER == "mock"
    assert s.TTS_PROVIDER == "mock"
    assert s.LLM_PROVIDER == "mock"
    assert s.VISION_PROVIDER == "mock"
    assert s.MESSAGING_PROVIDER == "mock"
    assert s.TELEPHONY_PROVIDER == "mock"


def test_env_example_contains_expected_keys_without_real_secrets() -> None:
    env_example = Path(__file__).resolve().parents[2] / ".env.example"
    assert env_example.exists()
    content = env_example.read_text(encoding="utf-8")
    for key in (
        "DATABASE_URL=",
        "S3_ENDPOINT_URL=",
        "S3_BUCKET_NAME=",
        "STT_PROVIDER=",
        "TTS_PROVIDER=",
        "LLM_PROVIDER=",
        "VISION_PROVIDER=",
        "MESSAGING_PROVIDER=",
        "TELEPHONY_PROVIDER=",
        "ANTHROPIC_API_KEY=",
        "OPENAI_API_KEY=",
    ):
        assert key in content
    # Ensure no real API key prefixes were accidentally committed
    assert "sk-ant-" not in content
    assert "sk-proj-" not in content
