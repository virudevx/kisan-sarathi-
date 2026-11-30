"""Factory functions that instantiate providers based on environment variables."""

import os

from app.config import settings
from providers.base import (
    LLMProvider,
    MessagingProvider,
    STTProvider,
    TelephonyProvider,
    TTSProvider,
    VisionProvider,
)
from providers.llm_api import AnthropicLLMProvider, OpenAICompatibleLLMProvider
from providers.llm_rule import RuleBasedLLMProvider
from providers.messaging_meta import MetaWhatsAppProvider
from providers.messaging_twilio import TwilioWhatsAppProvider
from providers.mock_providers import (
    MockLLMProvider,
    MockMessagingProvider,
    MockSTTProvider,
    MockTelephonyProvider,
    MockTTSProvider,
    MockVisionProvider,
)
from providers.stt_openai import OpenAISTTProvider
from providers.telephony_adapters import ExotelTelephonyProvider, TwilioTelephonyProvider
from providers.tts_sarvam import CachedTTSProvider, SarvamTTSProvider


def _selected(env_key: str, default_value: str) -> str:
    return os.getenv(env_key, default_value).strip().lower()


def get_stt_provider(name: str | None = None) -> STTProvider:
    """Return the configured STTProvider instance."""
    provider = (name or _selected("STT_PROVIDER", settings.STT_PROVIDER)).lower()
    if provider == "mock":
        return MockSTTProvider()
    if provider == "openai":
        return OpenAISTTProvider.for_openai()
    if provider == "groq":
        return OpenAISTTProvider.for_groq()
    raise ValueError(f"Unsupported STT_PROVIDER: {provider}")


def get_tts_provider(name: str | None = None) -> TTSProvider:
    """Return the configured TTSProvider instance (wrapped with phrase cache)."""
    provider = (name or _selected("TTS_PROVIDER", settings.TTS_PROVIDER)).lower()
    if provider == "mock":
        return CachedTTSProvider(MockTTSProvider())
    if provider == "sarvam":
        return CachedTTSProvider(SarvamTTSProvider())
    raise ValueError(f"Unsupported TTS_PROVIDER: {provider}")


def get_llm_provider(name: str | None = None) -> LLMProvider:
    """Return the configured LLMProvider instance."""
    provider = (name or _selected("LLM_PROVIDER", settings.LLM_PROVIDER)).lower()
    if provider == "mock":
        return MockLLMProvider()
    if provider == "rule":
        return RuleBasedLLMProvider()
    if provider == "anthropic":
        return AnthropicLLMProvider()
    if provider == "openai":
        return OpenAICompatibleLLMProvider.for_openai()
    if provider == "groq":
        return OpenAICompatibleLLMProvider.for_groq()
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")


def get_vision_provider(name: str | None = None) -> VisionProvider:
    """Return the configured VisionProvider instance."""
    provider = (name or _selected("VISION_PROVIDER", settings.VISION_PROVIDER)).lower()
    if provider == "mock":
        return MockVisionProvider()
    raise ValueError(f"Unsupported VISION_PROVIDER: {provider}")


def get_messaging_provider(name: str | None = None) -> MessagingProvider:
    """Return the configured MessagingProvider instance."""
    provider = (name or _selected("MESSAGING_PROVIDER", settings.MESSAGING_PROVIDER)).lower()
    if provider == "mock":
        return MockMessagingProvider()
    if provider == "meta":
        return MetaWhatsAppProvider()
    if provider == "twilio":
        return TwilioWhatsAppProvider()
    raise ValueError(f"Unsupported MESSAGING_PROVIDER: {provider}")


def get_telephony_provider(name: str | None = None) -> TelephonyProvider:
    """Return the configured TelephonyProvider instance."""
    provider = (name or _selected("TELEPHONY_PROVIDER", settings.TELEPHONY_PROVIDER)).lower()
    if provider == "mock":
        return MockTelephonyProvider()
    if provider == "twilio":
        return TwilioTelephonyProvider()
    if provider == "exotel":
        return ExotelTelephonyProvider()
    raise ValueError(f"Unsupported TELEPHONY_PROVIDER: {provider}")
