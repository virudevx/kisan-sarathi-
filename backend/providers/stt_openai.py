"""OpenAI / Groq Whisper-compatible STTProvider implementation."""

import math
import os
import time
from typing import Any

import httpx

from app.config import settings
from providers.audio import convert_to_16k_mono_wav
from providers.base import STTProvider
from providers.glossary import format_glossary_prompt, post_correct_with_glossary


class STTProviderError(RuntimeError):
    """Raised when the remote STT API fails after retries."""


class OpenAISTTProvider(STTProvider):
    """Whisper-family STT provider supporting OpenAI and Groq endpoints."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = "https://api.openai.com/v1",
        model: str = "whisper-1",
        timeout_seconds: float = 8.0,
        max_retries: int = 2,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._client = http_client

    @classmethod
    def for_openai(cls) -> "OpenAISTTProvider":
        return cls(
            api_key=os.getenv("OPENAI_API_KEY", settings.OPENAI_API_KEY),
            base_url="https://api.openai.com/v1",
            model=os.getenv("OPENAI_STT_MODEL", settings.OPENAI_STT_MODEL),
            timeout_seconds=float(os.getenv("STT_TIMEOUT_SECONDS", settings.STT_TIMEOUT_SECONDS)),
        )

    @classmethod
    def for_groq(cls) -> "OpenAISTTProvider":
        return cls(
            api_key=os.getenv("GROQ_API_KEY", settings.GROQ_API_KEY),
            base_url="https://api.groq.com/openai/v1",
            model=os.getenv("GROQ_STT_MODEL", settings.GROQ_STT_MODEL),
            timeout_seconds=float(os.getenv("STT_TIMEOUT_SECONDS", settings.STT_TIMEOUT_SECONDS)),
        )

    @staticmethod
    def _estimate_confidence(payload: dict[str, Any]) -> float:
        segments = payload.get("segments")
        if isinstance(segments, list) and segments:
            avg_logprobs = [
                float(s["avg_logprob"])
                for s in segments
                if isinstance(s, dict) and s.get("avg_logprob") is not None
            ]
            if avg_logprobs:
                mean_lp = sum(avg_logprobs) / len(avg_logprobs)
                # exp(logprob) maps [-inf, 0] -> [0, 1]
                return round(max(0.0, min(1.0, math.exp(mean_lp))), 4)
        text = str(payload.get("text", "")).strip()
        return 0.85 if text else 0.0

    def _post_transcription(
        self,
        wav_bytes: bytes,
        lang_hint: str | None,
        prompt_text: str,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise STTProviderError("STT API key is not configured")

        url = f"{self.base_url}/audio/transcriptions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        data: dict[str, Any] = {
            "model": self.model,
            "response_format": "verbose_json",
        }
        if lang_hint and lang_hint in {"mr", "hi", "en"}:
            data["language"] = lang_hint
        if prompt_text:
            data["prompt"] = prompt_text

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                files = {"file": ("audio.wav", wav_bytes, "audio/wav")}
                if self._client is not None:
                    resp = self._client.post(
                        url,
                        headers=headers,
                        data=data,
                        files=files,
                        timeout=self.timeout_seconds,
                    )
                else:
                    with httpx.Client(timeout=self.timeout_seconds) as client:
                        resp = client.post(url, headers=headers, data=data, files=files)

                if resp.status_code in {429, 500, 502, 503, 504} and attempt < self.max_retries:
                    time.sleep(0.25 * (2**attempt))
                    continue

                resp.raise_for_status()
                return resp.json()
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_exc = exc
                if attempt < self.max_retries and (
                    isinstance(exc, (httpx.TimeoutException, httpx.TransportError))
                    or (isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code >= 500)
                ):
                    time.sleep(0.25 * (2**attempt))
                    continue
                raise STTProviderError(f"STT transcription request failed: {exc}") from exc

        raise STTProviderError(f"STT transcription exhausted retries: {last_exc}")

    def transcribe(
        self,
        audio_bytes: bytes,
        mime: str = "audio/wav",
        lang_hint: str | None = None,
    ) -> dict[str, Any]:
        if not audio_bytes:
            return {"text": "", "lang": lang_hint or "mr", "confidence": 0.0}

        wav_bytes = convert_to_16k_mono_wav(audio_bytes, mime=mime)
        prompt_text = format_glossary_prompt()
        payload = self._post_transcription(wav_bytes, lang_hint=lang_hint, prompt_text=prompt_text)

        raw_text = str(payload.get("text", "")).strip()
        corrected = post_correct_with_glossary(raw_text)
        detected_lang = str(payload.get("language") or lang_hint or "mr").lower()[:2]
        if detected_lang not in {"mr", "hi", "en"}:
            detected_lang = lang_hint if lang_hint in {"mr", "hi", "en"} else "mr"

        return {
            "text": corrected,
            "lang": detected_lang,
            "confidence": self._estimate_confidence(payload),
        }
