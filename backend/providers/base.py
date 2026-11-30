"""Abstract base interfaces for all external AI and communication providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ToolCall:
    """Normalized representation of an LLM tool invocation."""

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class LLMResponse:
    """Normalized response returned by an LLMProvider."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: Any = None


class STTProvider(ABC):
    """Speech-to-Text provider interface."""

    @abstractmethod
    def transcribe(
        self,
        audio_bytes: bytes,
        mime: str = "audio/wav",
        lang_hint: str | None = None,
    ) -> dict[str, Any]:
        """Transcribe audio bytes and return {'text': str, 'lang': str, 'confidence': float}."""


class TTSProvider(ABC):
    """Text-to-Speech provider interface."""

    @abstractmethod
    def synthesize(self, text: str, lang: str = "mr") -> bytes:
        """Synthesize spoken audio bytes for the given text and language."""


class LLMProvider(ABC):
    """Large Language Model provider interface with tool-calling support."""

    @abstractmethod
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
    ) -> LLMResponse:
        """Generate a response (with optional tool_calls) given messages, tools, and system prompt."""


class VisionProvider(ABC):
    """Multimodal document/image extraction provider interface."""

    @abstractmethod
    def extract(
        self,
        image_bytes: bytes,
        schema_hint: str | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Extract structured fields from an image or document."""


class MessagingProvider(ABC):
    """Messaging channel provider interface (e.g., WhatsApp Cloud API / Twilio)."""

    @abstractmethod
    def send_text(self, to: str, text: str) -> dict[str, Any]:
        """Send a free-form text message to a recipient phone number."""

    @abstractmethod
    def send_template(
        self,
        to: str,
        template_name: str,
        variables: list[str] | dict[str, Any] | None = None,
        lang: str = "mr",
    ) -> dict[str, Any]:
        """Send an approved template message to a recipient phone number."""

    @abstractmethod
    def download_media(self, media_id: str) -> tuple[bytes, str]:
        """Download media by provider ID and return (bytes, mime_type)."""


class TelephonyProvider(ABC):
    """Voice telephony media-stream provider interface (e.g., Exotel / Twilio)."""

    @abstractmethod
    def parse_stream_event(self, raw_message: str | bytes) -> dict[str, Any]:
        """Decode an inbound WebSocket stream event into a normalized dict."""

    @abstractmethod
    def format_audio_frame(self, audio_bytes: bytes, stream_id: str | None = None) -> str | bytes:
        """Format outbound audio bytes for the provider media stream."""

    @abstractmethod
    def hangup(self, call_sid: str) -> dict[str, Any]:
        """Terminate an active call."""
