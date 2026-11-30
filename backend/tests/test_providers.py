"""Tests for provider interfaces, mock implementations, and env-var factories."""

import json
import pytest

from providers.base import (
    LLMProvider,
    LLMResponse,
    MessagingProvider,
    STTProvider,
    TelephonyProvider,
    TTSProvider,
    VisionProvider,
)
from providers.factory import (
    get_llm_provider,
    get_messaging_provider,
    get_stt_provider,
    get_telephony_provider,
    get_tts_provider,
    get_vision_provider,
)


def test_factories_return_mock_providers(monkeypatch) -> None:
    for var in (
        "STT_PROVIDER",
        "TTS_PROVIDER",
        "LLM_PROVIDER",
        "VISION_PROVIDER",
        "MESSAGING_PROVIDER",
        "TELEPHONY_PROVIDER",
    ):
        monkeypatch.setenv(var, "mock")

    assert isinstance(get_stt_provider(), STTProvider)
    assert isinstance(get_tts_provider(), TTSProvider)
    assert isinstance(get_llm_provider(), LLMProvider)
    assert isinstance(get_vision_provider(), VisionProvider)
    assert isinstance(get_messaging_provider(), MessagingProvider)
    assert isinstance(get_telephony_provider(), TelephonyProvider)


def test_factory_rejects_unknown_provider(monkeypatch) -> None:
    monkeypatch.setenv("STT_PROVIDER", "nonexistent")
    with pytest.raises(ValueError, match="Unsupported STT_PROVIDER"):
        get_stt_provider()


def test_mock_stt_provider() -> None:
    stt = get_stt_provider("mock")
    result = stt.transcribe(b"fake-audio-bytes", mime="audio/ogg", lang_hint="hi")
    assert set(result.keys()) == {"text", "lang", "confidence"}
    assert result["lang"] == "hi"
    assert isinstance(result["text"], str) and len(result["text"]) > 0
    assert 0.0 <= result["confidence"] <= 1.0

    empty = stt.transcribe(b"", mime="audio/wav", lang_hint="mr")
    assert empty["text"] == ""
    assert empty["confidence"] == 0.0


def test_mock_tts_provider() -> None:
    tts = get_tts_provider("mock")
    audio = tts.synthesize("नमस्कार", lang="mr")
    assert isinstance(audio, bytes)
    assert audio.startswith(b"RIFF")


def test_mock_llm_provider() -> None:
    llm = get_llm_provider("mock")
    resp = llm.chat(
        messages=[{"role": "user", "content": "माझ्या सोयाबीनचे नुकसान झाले"}],
        tools=[{"name": "classify_category", "parameters": {}}],
        system="You are Kisan Saathi.",
    )
    assert isinstance(resp, LLMResponse)
    assert isinstance(resp.text, str) and len(resp.text) > 0
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "classify_category"
    assert resp.tool_calls[0].arguments["category"] == "CROP_DAMAGE_DISEASE"


def test_mock_vision_provider() -> None:
    vision = get_vision_provider("mock")
    extracted = vision.extract(b"fake-image-bytes", schema_hint="seed_packet")
    assert isinstance(extracted, dict)
    assert extracted["schema"] == "seed_packet"
    assert "fields" in extracted


def test_mock_messaging_provider() -> None:
    msg = get_messaging_provider("mock")
    res_text = msg.send_text("+919876543210", "नमस्कार")
    assert res_text["status"] == "sent"
    res_tpl = msg.send_template("+919876543210", "complaint_update", ["KS-2026-000001"], lang="mr")
    assert res_tpl["status"] == "sent"
    media_bytes, mime = msg.download_media("media-123")
    assert isinstance(media_bytes, bytes) and len(media_bytes) > 0
    assert mime == "image/jpeg"


def test_mock_telephony_provider() -> None:
    tel = get_telephony_provider("mock")
    frame = tel.format_audio_frame(b"pcm-audio", stream_id="stream-1")
    parsed = tel.parse_stream_event(frame)
    assert parsed["event"] == "media"
    assert parsed["audio"] == b"pcm-audio"
    hangup_res = tel.hangup("CA123")
    assert json.loads(json.dumps(hangup_res))["status"] == "completed"
