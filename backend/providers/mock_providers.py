"""Deterministic mock implementations of all provider interfaces for offline testing."""

import base64
import json
from typing import Any

from providers.base import (
    LLMProvider,
    LLMResponse,
    MessagingProvider,
    STTProvider,
    TelephonyProvider,
    ToolCall,
    TTSProvider,
    VisionProvider,
)


class MockSTTProvider(STTProvider):
    """Deterministic STT mock returning a fixed transcript in the hinted language."""

    _SAMPLES = {
        "mr": "माझ्या सोयाबीन पिकाचे पावसामुळे नुकसान झाले आहे.",
        "hi": "मेरी सोयाबीन की फसल बारिश से खराब हो गई है।",
        "en": "My soybean crop was damaged due to heavy rain.",
    }

    def transcribe(
        self,
        audio_bytes: bytes,
        mime: str = "audio/wav",
        lang_hint: str | None = None,
    ) -> dict[str, Any]:
        if not audio_bytes:
            return {"text": "", "lang": lang_hint or "mr", "confidence": 0.0}
        lang = lang_hint if lang_hint in self._SAMPLES else "mr"
        return {
            "text": self._SAMPLES[lang],
            "lang": lang,
            "confidence": 0.95,
        }


class MockTTSProvider(TTSProvider):
    """Deterministic TTS mock returning a minimal valid WAV header + payload."""

    def synthesize(self, text: str, lang: str = "mr") -> bytes:
        payload = f"MOCK_TTS:{lang}:{text}".encode("utf-8")
        # Minimal RIFF/WAV-like deterministic byte envelope for tests
        return b"RIFF" + len(payload).to_bytes(4, "little") + b"WAVE" + payload


class MockLLMProvider(LLMProvider):
    """Deterministic LLM mock supporting basic replies and tool call simulation."""

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
    ) -> LLMResponse:
        last_user_msg = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                last_user_msg = str(msg.get("content", ""))
                break

        tool_calls: list[ToolCall] = []
        if tools and last_user_msg:
            first_tool_name = tools[0].get("name") or tools[0].get("function", {}).get("name")
            if first_tool_name == "classify_category":
                tool_calls.append(
                    ToolCall(
                        id="mock_call_1",
                        name=first_tool_name,
                        arguments={"category": "CROP_DAMAGE_DISEASE", "confidence": 0.9},
                    )
                )

        reply = "नमस्कार! कृपया तुमची समस्या सांगा, आम्ही मदत करू."
        if "english" in last_user_msg.lower():
            reply = "Hello! Please tell me your agricultural problem."

        return LLMResponse(
            text=reply,
            tool_calls=tool_calls,
            raw={"mock": True, "system_len": len(system or "")},
        )


class MockVisionProvider(VisionProvider):
    """Deterministic Vision mock returning structured extraction fields."""

    def extract(
        self,
        image_bytes: bytes,
        schema_hint: str | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        hint = schema_hint if isinstance(schema_hint, str) else "seed_packet"
        return {
            "schema": hint,
            "byte_length": len(image_bytes),
            "fields": {
                "company": {"value": "Mock Seeds Ltd", "confidence": 0.92},
                "batch_number": {"value": "KS-BATCH-001", "confidence": 0.90},
            },
        }


class MockMessagingProvider(MessagingProvider):
    """Deterministic Messaging mock storing sent messages in memory."""

    def __init__(self) -> None:
        self.sent_messages: list[dict[str, Any]] = []

    def send_text(self, to: str, text: str) -> dict[str, Any]:
        record = {
            "id": f"mock-msg-{len(self.sent_messages) + 1}",
            "type": "text",
            "to": to,
            "text": text,
            "status": "sent",
        }
        self.sent_messages.append(record)
        return record

    def send_template(
        self,
        to: str,
        template_name: str,
        variables: list[str] | dict[str, Any] | None = None,
        lang: str = "mr",
    ) -> dict[str, Any]:
        record = {
            "id": f"mock-tpl-{len(self.sent_messages) + 1}",
            "type": "template",
            "to": to,
            "template_name": template_name,
            "variables": variables or [],
            "lang": lang,
            "status": "sent",
        }
        self.sent_messages.append(record)
        return record

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        content = f"mock-media-bytes:{media_id}".encode("utf-8")
        return content, "image/jpeg"


class MockTelephonyProvider(TelephonyProvider):
    """Deterministic Telephony mock for WebSocket stream events and hangups."""

    def parse_stream_event(self, raw_message: str | bytes) -> dict[str, Any]:
        if isinstance(raw_message, bytes):
            return {"event": "media", "audio": raw_message}
        data = json.loads(raw_message)
        event = data.get("event", "unknown")
        if event == "media" and "media" in data and "payload" in data["media"]:
            return {
                "event": "media",
                "stream_id": data.get("streamSid"),
                "audio": base64.b64decode(data["media"]["payload"]),
            }
        return data

    def format_audio_frame(self, audio_bytes: bytes, stream_id: str | None = None) -> str:
        return json.dumps(
            {
                "event": "media",
                "streamSid": stream_id or "mock-stream",
                "media": {"payload": base64.b64encode(audio_bytes).decode("ascii")},
            }
        )

    def hangup(self, call_sid: str) -> dict[str, Any]:
        return {"call_sid": call_sid, "status": "completed"}
