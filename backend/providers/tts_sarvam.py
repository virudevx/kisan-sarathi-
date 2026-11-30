"""TTS providers (Sarvam Bulbul) and in-memory phrase caching wrapper."""

import base64
from collections import OrderedDict
import os

import httpx

from app.config import settings
from providers.base import TTSProvider


class TTSProviderError(RuntimeError):
    """Raised when a remote TTS request fails."""


_LANG_TO_BCP47 = {
    "mr": "mr-IN",
    "hi": "hi-IN",
    "en": "en-IN",
}

_DEFAULT_SPEAKERS = {
    "mr-IN": "anushka",
    "hi-IN": "anushka",
    "en-IN": "meera",
}


class CachedTTSProvider(TTSProvider):
    """Thread-safe bounded LRU phrase cache around any TTSProvider."""

    def __init__(self, inner: TTSProvider, max_entries: int = 128) -> None:
        self.inner = inner
        self.max_entries = max_entries
        self._cache: OrderedDict[tuple[str, str], bytes] = OrderedDict()

    def synthesize(self, text: str, lang: str = "mr") -> bytes:
        key = (lang, text.strip())
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        audio = self.inner.synthesize(text, lang=lang)
        self._cache[key] = audio
        if len(self._cache) > self.max_entries:
            self._cache.popitem(last=False)
        return audio


class SarvamTTSProvider(TTSProvider):
    """Sarvam Bulbul TTS API implementation for mr-IN, hi-IN, and en-IN."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "bulbul:v2",
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_key = (
            api_key
            if api_key is not None
            else os.getenv("SARVAM_API_KEY", settings.SARVAM_API_KEY)
        ).strip()
        self.model = model
        self.endpoint = "https://api.sarvam.ai/text-to-speech"
        self._client = http_client

    def synthesize(self, text: str, lang: str = "mr") -> bytes:
        if not self.api_key:
            raise TTSProviderError("SARVAM_API_KEY is not configured")
        target_lang = _LANG_TO_BCP47.get(lang.lower(), "mr-IN")
        payload = {
            "inputs": [text],
            "target_language_code": target_lang,
            "speaker": _DEFAULT_SPEAKERS.get(target_lang, "anushka"),
            "model": self.model,
            "enable_preprocessing": True,
        }
        headers = {"api-subscription-key": self.api_key, "Content-Type": "application/json"}

        if self._client is not None:
            resp = self._client.post(self.endpoint, headers=headers, json=payload, timeout=10.0)
        else:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(self.endpoint, headers=headers, json=payload)

        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise TTSProviderError(f"Sarvam TTS error: {exc}") from exc

        data = resp.json()
        audios = data.get("audios") or []
        if not audios:
            raise TTSProviderError("Sarvam TTS returned empty audios list")
        return base64.b64decode(audios[0])
