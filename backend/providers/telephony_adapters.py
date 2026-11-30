"""Telephony media-stream adapters for Twilio Media Streams and Exotel Voicebot."""

import base64
import json
import os
from typing import Any

import httpx

from app.config import settings
from providers.base import TelephonyProvider


class TwilioTelephonyProvider(TelephonyProvider):
    """Twilio Media Streams WebSocket adapter."""

    requires_mulaw_8k: bool = True
    requires_start_event: bool = True

    def __init__(
        self,
        *,
        account_sid: str | None = None,
        auth_token: str | None = None,
    ) -> None:
        self.account_sid = (
            account_sid
            if account_sid is not None
            else os.getenv("TWILIO_ACCOUNT_SID", settings.TWILIO_ACCOUNT_SID)
        ).strip()
        self.auth_token = (
            auth_token
            if auth_token is not None
            else os.getenv("TWILIO_AUTH_TOKEN", settings.TWILIO_AUTH_TOKEN)
        ).strip()

    def parse_stream_event(self, raw_message: str | bytes) -> dict[str, Any]:
        if isinstance(raw_message, bytes):
            return {"event": "media", "audio": raw_message}
        data = json.loads(raw_message)
        event = data.get("event", "unknown")
        if event == "start":
            start = data.get("start") or {}
            custom = start.get("customParameters") or {}
            return {
                "event": "start",
                "stream_id": data.get("streamSid") or start.get("streamSid"),
                "call_sid": start.get("callSid"),
                "caller_id": custom.get("from") or start.get("from") or custom.get("caller"),
                "lang": custom.get("lang"),
            }
        if event == "media":
            media = data.get("media") or {}
            payload = media.get("payload", "")
            return {
                "event": "media",
                "stream_id": data.get("streamSid"),
                "audio": base64.b64decode(payload) if payload else b"",
            }
        if event == "stop":
            return {"event": "stop", "stream_id": data.get("streamSid")}
        return data

    def format_audio_frame(self, audio_bytes: bytes, stream_id: str | None = None) -> str:
        return json.dumps(
            {
                "event": "media",
                "streamSid": stream_id or "",
                "media": {"payload": base64.b64encode(audio_bytes).decode("ascii")},
            }
        )

    def format_clear_frame(self, stream_id: str | None = None) -> str:
        return json.dumps({"event": "clear", "streamSid": stream_id or ""})

    def hangup(self, call_sid: str) -> dict[str, Any]:
        if not self.account_sid or not self.auth_token:
            return {"call_sid": call_sid, "status": "skipped_no_credentials"}
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Calls/{call_sid}.json"
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(url, auth=(self.account_sid, self.auth_token), data={"Status": "completed"})
            resp.raise_for_status()
            return resp.json()


class ExotelTelephonyProvider(TelephonyProvider):
    """Exotel Voicebot WebSocket stream adapter."""

    requires_mulaw_8k: bool = True
    requires_start_event: bool = True

    def parse_stream_event(self, raw_message: str | bytes) -> dict[str, Any]:
        if isinstance(raw_message, bytes):
            return {"event": "media", "audio": raw_message}
        data = json.loads(raw_message)
        event = data.get("event", "unknown")
        if event == "start":
            start = data.get("start") or {}
            custom = start.get("custom_parameters") or {}
            return {
                "event": "start",
                "stream_id": data.get("stream_sid") or start.get("stream_sid"),
                "call_sid": start.get("call_sid"),
                "caller_id": start.get("from") or data.get("from"),
                "lang": start.get("lang") or custom.get("lang"),
            }
        if event == "media":
            media = data.get("media") or {}
            payload = media.get("payload", "")
            return {
                "event": "media",
                "stream_id": data.get("stream_sid"),
                "audio": base64.b64decode(payload) if payload else b"",
            }
        if event == "stop":
            return {"event": "stop", "stream_id": data.get("stream_sid")}
        return data

    def format_audio_frame(self, audio_bytes: bytes, stream_id: str | None = None) -> str:
        return json.dumps(
            {
                "event": "media",
                "stream_sid": stream_id or "",
                "media": {"payload": base64.b64encode(audio_bytes).decode("ascii")},
            }
        )

    def format_clear_frame(self, stream_id: str | None = None) -> str:
        return json.dumps({"event": "clear", "stream_sid": stream_id or ""})

    def hangup(self, call_sid: str) -> dict[str, Any]:
        return {"call_sid": call_sid, "status": "completed"}
