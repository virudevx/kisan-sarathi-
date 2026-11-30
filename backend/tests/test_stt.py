"""Tests for Phase 4 STT abstraction, audio conversion, glossary post-correction, and eval_stt."""

import io
import json
from pathlib import Path
import subprocess
import sys
import wave

import httpx
import pytest

from providers.audio import AudioConversionError, convert_to_16k_mono_wav
from providers.factory import get_stt_provider
from providers.glossary import (
    format_glossary_prompt,
    load_glossary,
    post_correct_with_glossary,
)
from providers.stt_mock import MockSTTProvider
from providers.stt_openai import OpenAISTTProvider, STTProviderError

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from eval_stt import compute_wer, evaluate_directory, print_report  # noqa: E402


def _make_wav_bytes(sample_rate: int = 8000, duration_ms: int = 200) -> bytes:
    buf = io.BytesIO()
    n_frames = int(sample_rate * duration_ms / 1000)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return buf.getvalue()


def _make_ogg_opus_bytes(tmp_path: Path) -> bytes:
    src_wav = tmp_path / "src.wav"
    dst_ogg = tmp_path / "src.ogg"
    src_wav.write_bytes(_make_wav_bytes(16000, 200))
    proc = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src_wav), "-c:a", "libopus", str(dst_ogg)],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        pytest.skip("libopus encoder not available in local ffmpeg build")
    return dst_ogg.read_bytes()


def test_convert_mulaw_8k_to_16k_mono_wav() -> None:
    # 1600 bytes of 8kHz mulaw = 200 ms
    mulaw_bytes = b"\xff" * 1600
    wav_bytes = convert_to_16k_mono_wav(mulaw_bytes, mime="audio/mulaw")
    assert wav_bytes[:4] == b"RIFF"

    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 16000
        assert wf.getsampwidth() == 2
        assert wf.getnframes() > 0


def test_ogg_opus_converts_and_transcribes_through_same_interface(tmp_path: Path) -> None:
    ogg_bytes = _make_ogg_opus_bytes(tmp_path)
    wav_bytes = convert_to_16k_mono_wav(ogg_bytes, mime="audio/ogg")
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getframerate() == 16000
        assert wf.getnchannels() == 1

    mock_stt = get_stt_provider("mock")
    assert isinstance(mock_stt, MockSTTProvider)
    res_mock = mock_stt.transcribe(ogg_bytes, mime="audio/ogg", lang_hint="mr")
    assert set(res_mock.keys()) == {"text", "lang", "confidence"}
    assert res_mock["lang"] == "mr"
    assert res_mock["confidence"] > 0.5


def test_glossary_loading_prompt_and_fuzzy_post_correction() -> None:
    terms = load_glossary()
    assert "soybean" in terms
    assert "PMFBY" in terms
    assert "सोयाबीन" in terms

    prompt = format_glossary_prompt(terms)
    assert "Agricultural terms:" in prompt
    assert "soybean" in prompt

    corrected = post_correct_with_glossary("My soybeen crop under pmfby had khariff loss", terms)
    assert "soybean" in corrected
    assert "PMFBY" in corrected
    assert "kharif" in corrected


def test_openai_stt_provider_transcribes_and_retries_with_mock_transport(tmp_path: Path) -> None:
    ogg_bytes = _make_ogg_opus_bytes(tmp_path)
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503, json={"error": "temporary overload"})
        payload = {
            "text": "My soybeen crop failed in khariff",
            "language": "en",
            "segments": [{"avg_logprob": -0.15}],
        }
        return httpx.Response(200, text=json.dumps(payload))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    stt = OpenAISTTProvider(
        api_key="test-key",
        model="whisper-1",
        timeout_seconds=8.0,
        max_retries=2,
        http_client=client,
    )
    result = stt.transcribe(ogg_bytes, mime="audio/ogg", lang_hint="en")
    assert attempts["count"] == 2
    assert result["lang"] == "en"
    assert "soybean" in result["text"]
    assert "kharif" in result["text"]
    assert 0.8 <= result["confidence"] <= 1.0


def test_openai_stt_provider_missing_key_or_empty_audio() -> None:
    stt = OpenAISTTProvider(api_key="")
    empty = stt.transcribe(b"", mime="audio/wav", lang_hint="hi")
    assert empty == {"text": "", "lang": "hi", "confidence": 0.0}

    with pytest.raises(STTProviderError, match="not configured"):
        stt.transcribe(_make_wav_bytes(), mime="audio/wav", lang_hint="mr")

    with pytest.raises(ValueError, match="empty"):
        convert_to_16k_mono_wav(b"", mime="audio/wav")

    with pytest.raises(AudioConversionError):
        convert_to_16k_mono_wav(b"not-valid-ogg-bytes", mime="audio/ogg")


def test_swapping_stt_provider_by_env_var(monkeypatch) -> None:
    monkeypatch.setenv("STT_PROVIDER", "mock")
    assert isinstance(get_stt_provider(), MockSTTProvider)

    monkeypatch.setenv("STT_PROVIDER", "openai")
    openai_p = get_stt_provider()
    assert isinstance(openai_p, OpenAISTTProvider)
    assert "openai.com" in openai_p.base_url

    monkeypatch.setenv("STT_PROVIDER", "groq")
    groq_p = get_stt_provider()
    assert isinstance(groq_p, OpenAISTTProvider)
    assert "groq.com" in groq_p.base_url
    assert groq_p.model == "whisper-large-v3"


def test_eval_stt_wer_and_report(tmp_path: Path, capsys) -> None:
    assert compute_wer("my soybean crop", "my soybean crop") == 0.0
    assert compute_wer("my soybean crop", "my cotton crop") == pytest.approx(1 / 3)

    for lang, ref in [("mr", "माझ्या सोयाबीन पिकाचे पावसामुळे नुकसान झाले आहे."), ("hi", "मेरी सोयाबीन की फसल बारिश से खराब हो गई है।"), ("en", "My soybean crop was damaged due to heavy rain.")]:
        lang_dir = tmp_path / lang
        lang_dir.mkdir()
        (lang_dir / "sample1.wav").write_bytes(_make_wav_bytes())
        (lang_dir / "sample1.txt").write_text(ref, encoding="utf-8")

    results = evaluate_directory(tmp_path, provider_name="mock")
    assert len(results) == 3
    assert all(r.wer == 0.0 for r in results)

    print_report(results)
    out = capsys.readouterr().out
    assert "Language=en" in out
    assert "Language=hi" in out
    assert "Language=mr" in out
    assert "Top 10 Worst Transcripts" in out
