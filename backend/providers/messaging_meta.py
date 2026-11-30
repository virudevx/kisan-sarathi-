"""Meta WhatsApp Cloud API MessagingProvider implementation."""

import os
from typing import Any

import httpx

from app.config import settings
from providers.base import MessagingProvider


class MessagingProviderError(RuntimeError):
    """Raised when a WhatsApp Cloud API request fails."""


class MetaWhatsAppProvider(MessagingProvider):
    """Meta WhatsApp Cloud API client behind the MessagingProvider interface."""

    def __init__(
        self,
        *,
        access_token: str | None = None,
        phone_number_id: str | None = None,
        api_version: str = "v21.0",
        http_client: httpx.Client | None = None,
    ) -> None:
        self.access_token = (
            access_token
            if access_token is not None
            else os.getenv("WHATSAPP_ACCESS_TOKEN", settings.WHATSAPP_ACCESS_TOKEN)
        ).strip()
        self.phone_number_id = (
            phone_number_id
            if phone_number_id is not None
            else os.getenv("WHATSAPP_PHONE_NUMBER_ID", settings.WHATSAPP_PHONE_NUMBER_ID)
        ).strip()
        self.base_url = f"https://graph.facebook.com/{api_version}"
        self._client = http_client

    def _headers(self) -> dict[str, str]:
        if not self.access_token:
            raise MessagingProviderError("WHATSAPP_ACCESS_TOKEN is not configured")
        return {"Authorization": f"Bearer {self.access_token}"}

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.phone_number_id:
            raise MessagingProviderError("WHATSAPP_PHONE_NUMBER_ID is not configured")
        url = f"{self.base_url}/{self.phone_number_id}/{path.lstrip('/')}"
        if self._client is not None:
            resp = self._client.post(url, headers=self._headers(), json=payload, timeout=10.0)
        else:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(url, headers=self._headers(), json=payload)
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise MessagingProviderError(f"Meta API error: {exc}") from exc
        return resp.json()

    def send_text(self, to: str, text: str) -> dict[str, Any]:
        return self._post(
            "messages",
            {
                "messaging_product": "whatsapp",
                "to": to.lstrip("+"),
                "type": "text",
                "text": {"body": text},
            },
        )

    def send_template(
        self,
        to: str,
        template_name: str,
        variables: list[str] | dict[str, Any] | None = None,
        lang: str = "mr",
    ) -> dict[str, Any]:
        lang_map = {"mr": "mr", "hi": "hi", "en": "en_US"}
        params = [
            {"type": "text", "text": str(v)}
            for v in (variables.values() if isinstance(variables, dict) else (variables or []))
        ]
        components = [{"type": "body", "parameters": params}] if params else []
        return self._post(
            "messages",
            {
                "messaging_product": "whatsapp",
                "to": to.lstrip("+"),
                "type": "template",
                "template": {
                    "name": template_name,
                    "language": {"code": lang_map.get(lang, lang)},
                    "components": components,
                },
            },
        )

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        meta_url = f"{self.base_url}/{media_id}"
        if self._client is not None:
            meta_resp = self._client.get(meta_url, headers=self._headers(), timeout=10.0)
            meta_resp.raise_for_status()
            meta = meta_resp.json()
            dl_resp = self._client.get(meta["url"], headers=self._headers(), timeout=20.0)
            dl_resp.raise_for_status()
            mime = meta.get("mime_type") or dl_resp.headers.get("content-type", "application/octet-stream")
            return dl_resp.content, mime

        with httpx.Client(timeout=20.0) as client:
            meta_resp = client.get(meta_url, headers=self._headers())
            meta_resp.raise_for_status()
            meta = meta_resp.json()
            dl_resp = client.get(meta["url"], headers=self._headers())
            dl_resp.raise_for_status()
            mime = meta.get("mime_type") or dl_resp.headers.get("content-type", "application/octet-stream")
            return dl_resp.content, mime
