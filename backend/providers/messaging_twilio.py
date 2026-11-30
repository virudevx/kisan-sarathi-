"""Twilio WhatsApp MessagingProvider implementation."""

import json
import os
import re
from typing import Any

import httpx

from app.config import settings
from providers.base import MessagingProvider
from providers.messaging_meta import MessagingProviderError


class TwilioWhatsAppProvider(MessagingProvider):
    """Twilio WhatsApp API client behind the MessagingProvider interface."""

    def __init__(
        self,
        *,
        account_sid: str | None = None,
        auth_token: str | None = None,
        from_number: str | None = None,
        http_client: httpx.Client | None = None,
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
        self.from_number = (
            from_number
            if from_number is not None
            else (
                os.getenv("TWILIO_WHATSAPP_NUMBER", settings.TWILIO_WHATSAPP_NUMBER).strip()
                or os.getenv("TWILIO_PHONE_NUMBER", settings.TWILIO_PHONE_NUMBER).strip()
            )
        ).strip()
        self._client = http_client

    @staticmethod
    def _wa_addr(phone: str) -> str:
        clean = phone.strip()
        raw = clean[len("whatsapp:") :] if clean.startswith("whatsapp:") else clean
        normalized = re.sub(r"[\s()-]+", "", raw)
        return f"whatsapp:{normalized}"

    def _auth(self) -> tuple[str, str]:
        if not self.account_sid or not self.auth_token:
            raise MessagingProviderError("Twilio credentials are not configured")
        return (self.account_sid, self.auth_token)

    def _sender(self) -> str:
        if not self.from_number:
            raise MessagingProviderError(
                "TWILIO_WHATSAPP_NUMBER (or TWILIO_PHONE_NUMBER) is not configured"
            )
        return self._wa_addr(self.from_number)

    def send_text(self, to: str, text: str) -> dict[str, Any]:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        data = {
            "From": self._sender(),
            "To": self._wa_addr(to),
            "Body": text,
        }
        if self._client is not None:
            resp = self._client.post(url, auth=self._auth(), data=data, timeout=10.0)
        else:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(url, auth=self._auth(), data=data)
        resp.raise_for_status()
        return resp.json()

    def send_template(
        self,
        to: str,
        template_name: str,
        variables: list[str] | dict[str, Any] | None = None,
        lang: str = "mr",
    ) -> dict[str, Any]:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        content_vars = (
            {str(k): str(v) for k, v in variables.items()}
            if isinstance(variables, dict)
            else {str(i + 1): str(v) for i, v in enumerate(variables or [])}
        )
        data = {
            "From": self._sender(),
            "To": self._wa_addr(to),
            "ContentSid": template_name,
            "ContentVariables": json.dumps(content_vars),
        }
        if self._client is not None:
            resp = self._client.post(url, auth=self._auth(), data=data, timeout=10.0)
        else:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(url, auth=self._auth(), data=data)
        resp.raise_for_status()
        return resp.json()

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        media_url = (
            media_id
            if media_id.startswith("http")
            else f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Media/{media_id}"
        )
        if self._client is not None:
            resp = self._client.get(media_url, auth=self._auth(), timeout=20.0, follow_redirects=True)
        else:
            with httpx.Client(timeout=20.0, follow_redirects=True) as client:
                resp = client.get(media_url, auth=self._auth())
        resp.raise_for_status()
        mime = resp.headers.get("content-type", "application/octet-stream").split(";")[0]
        return resp.content, mime
