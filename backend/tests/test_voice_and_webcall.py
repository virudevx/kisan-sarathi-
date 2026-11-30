"""Tests for Phase 6 TTS, VAD, WebSocket voice stream, barge-in, webcall, and telephony adapters."""

import base64
import hashlib
import hmac
import io
import json
import logging
import math
import re
import struct
import time
from typing import Any
import wave

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from api import voice_ws, webcall
from api.voice_vad import VoiceActivityDetector, format_spoken_code_reply
from app.db import Base, get_db
from app.main import app
from app.models import Complaint, Conversation
from engine.state import ConversationStage
from providers.audio import convert_to_mulaw_8k_raw
from providers.base import LLMProvider, LLMResponse, STTProvider, ToolCall, TTSProvider
from providers.factory import get_telephony_provider, get_tts_provider
from providers.mock_providers import MockSTTProvider, MockTelephonyProvider, MockTTSProvider
from providers.telephony_adapters import ExotelTelephonyProvider, TwilioTelephonyProvider
from providers.tts_sarvam import CachedTTSProvider, SarvamTTSProvider

# Loud mu-law byte (0x00 = max negative amplitude) vs silent mu-law byte (0xFF = 0)
_LOUD_MULAW_FRAME = b"\x00" * 1600  # 200 ms at 8 kHz
_SILENT_MULAW_FRAME = b"\xff" * 4800  # 600 ms at 8 kHz (> 500 ms hangover)


class ScriptedVoiceLLM(LLMProvider):
    def __init__(self, turns: list[LLMResponse]):
        self._turns = list(turns)

    def chat(self, messages, tools=None, system=None) -> LLMResponse:
        if not self._turns:
            return LLMResponse(text="कृपया माहिती सांगा.", tool_calls=[])
        return self._turns.pop(0)


class CountingTTS(TTSProvider):
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def synthesize(self, text: str, lang: str = "mr") -> bytes:
        self.calls.append((lang, text))
        return f"WAV:{lang}:{text}".encode("utf-8")


class SlowMockSTT(STTProvider):
    def transcribe(self, audio_bytes: bytes, mime: str = "audio/wav", lang_hint: str | None = None) -> dict[str, Any]:
        time.sleep(0.05)
        return {"text": "माझा पीक विमा क्लेम अडकला आहे", "lang": lang_hint or "mr", "confidence": 0.92}


@pytest.fixture()
def voice_env(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "")
    engine = create_engine(
        f"sqlite:///{tmp_path / 'voice_test.db'}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    SessionFactory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    tts = CachedTTSProvider(CountingTTS())
    stt = MockSTTProvider()
    telephony = MockTelephonyProvider()
    llm_holder = {"llm": ScriptedVoiceLLM([])}

    def override_get_db():
        with SessionFactory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[webcall.get_webcall_stt_dep] = lambda: stt
    app.dependency_overrides[webcall.get_webcall_tts_dep] = lambda: tts
    app.dependency_overrides[webcall.get_webcall_llm_dep] = lambda: llm_holder["llm"]

    app.dependency_overrides[voice_ws.get_voice_session_factory] = lambda: SessionFactory
    app.dependency_overrides[voice_ws.get_voice_stt_dep] = lambda: stt
    app.dependency_overrides[voice_ws.get_voice_tts_dep] = lambda: tts
    app.dependency_overrides[voice_ws.get_voice_llm_dep] = lambda: llm_holder["llm"]
    app.dependency_overrides[voice_ws.get_voice_telephony_dep] = lambda: telephony

    client = TestClient(app)
    yield {
        "client": client,
        "SessionFactory": SessionFactory,
        "tts": tts,
        "llm_holder": llm_holder,
    }
    app.dependency_overrides.clear()
    engine.dispose()


def test_sarvam_tts_and_phrase_cache(monkeypatch) -> None:
    observed_langs: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        observed_langs.append(body["target_language_code"])
        return httpx.Response(200, json={"audios": [base64.b64encode(b"RIFFWAVE_AUDIO").decode("ascii")]})

    sarvam = SarvamTTSProvider(
        api_key="test-sarvam-key",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    cached = CachedTTSProvider(sarvam)

    a1 = cached.synthesize("जी, एक मिनिट.", lang="mr")
    a2 = cached.synthesize("जी, एक मिनिट.", lang="mr")
    a3 = cached.synthesize("जी, एक मिनट।", lang="hi")
    a4 = cached.synthesize("One moment", lang="en")

    assert a1 == b"RIFFWAVE_AUDIO"
    assert a1 == a2
    assert observed_langs == ["mr-IN", "hi-IN", "en-IN"]
    assert a3 == b"RIFFWAVE_AUDIO" and a4 == b"RIFFWAVE_AUDIO"

    monkeypatch.setenv("TTS_PROVIDER", "sarvam")
    p = get_tts_provider()
    assert isinstance(p, CachedTTSProvider)
    assert isinstance(p.inner, SarvamTTSProvider)


def test_vad_segments_speech_and_silence() -> None:
    vad = VoiceActivityDetector(silence_ms=500)
    started, utt1 = vad.process_frame(_LOUD_MULAW_FRAME)
    assert started is True
    assert utt1 is None

    started2, utt2 = vad.process_frame(_SILENT_MULAW_FRAME)
    assert started2 is False
    assert utt2 is not None
    assert len(utt2) == len(_LOUD_MULAW_FRAME) + len(_SILENT_MULAW_FRAME)


def test_webcall_widget_and_full_voice_complaint(voice_env, caplog) -> None:
    caplog.set_level(logging.INFO, logger="api.webcall")
    client: TestClient = voice_env["client"]
    SessionFactory = voice_env["SessionFactory"]

    html_resp = client.get("/call")
    assert html_resp.status_code == 200
    assert "Call Kisan Saathi" in html_resp.text
    assert "MediaRecorder" in html_resp.text

    voice_env["llm_holder"]["llm"] = ScriptedVoiceLLM(
        [
            LLMResponse(
                text="तुमच्या पिकाचे नुकसान झाल्याचे समजले.",
                tool_calls=[
                    ToolCall("1", "classify_category", {"category": "CROP_INSURANCE", "confidence": 0.95, "urgency_hint": "HIGH"}),
                    ToolCall(
                        "2",
                        "update_slots",
                        {
                            "slots": {
                                "farmer_name": "Kisan Rao",
                                "district": "Beed",
                                "taluka": "Majalgaon",
                                "village": "Dindrud",
                                "problem_description": "Crop insurance pending",
                                "crop": "soybean",
                                "season": "kharif",
                                "loss_date": "2026-10-12",
                            }
                        },
                    ),
                ],
            ),
            LLMResponse(text="", tool_calls=[]),  # evidence turn -> CONFIRM read-back
            LLMResponse(text="", tool_calls=[ToolCall("3", "confirm_and_register", {"confirmed": True})]),
        ]
    )

    r1 = client.post(
        "/api/webcall/turn",
        data={"phone": "+919812345678", "lang_hint": "mr"},
        files={"audio": ("turn1.wav", b"fake-audio-1", "audio/wav")},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["latency_ms"] < 2500.0
    assert base64.b64decode(d1["audio_base64"]).startswith(b"WAV:mr:")
    cid = d1["conversation_id"]

    r2 = client.post(
        "/api/webcall/turn",
        data={"phone": "+919812345678", "conversation_id": str(cid), "lang_hint": "mr"},
        files={"audio": ("turn2.wav", b"fake-audio-2", "audio/wav")},
    )
    assert r2.status_code == 200
    assert r2.json()["stage"] == ConversationStage.CONFIRM.value

    r3 = client.post(
        "/api/webcall/turn",
        data={"phone": "+919812345678", "conversation_id": str(cid), "lang_hint": "mr"},
        files={"audio": ("turn3.wav", b"fake-audio-3", "audio/wav")},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["stage"] == ConversationStage.REGISTERED.value
    assert re.search(r"KS-\d{4}-\d{6}", d3["reply_text"])
    assert "व्हाट्सअप" in d3["spoken_text"] or "SMS" in d3["spoken_text"]
    assert "Webcall turn" in caplog.text and "latency_ms=" in caplog.text

    with SessionFactory() as db:
        assert db.query(Complaint).count() == 1


def test_voice_ws_greeting_barge_in_full_complaint_and_hangup(voice_env) -> None:
    client: TestClient = voice_env["client"]
    SessionFactory = voice_env["SessionFactory"]

    voice_env["llm_holder"]["llm"] = ScriptedVoiceLLM(
        [
            LLMResponse(
                text="कृपया तपशील द्या.",
                tool_calls=[
                    ToolCall("1", "classify_category", {"category": "PM_KISAN", "confidence": 0.96, "urgency_hint": "LOW"}),
                    ToolCall(
                        "2",
                        "update_slots",
                        {
                            "slots": {
                                "farmer_name": "Ganesh Shinde",
                                "district": "Nashik",
                                "taluka": "Sinnar",
                                "village": "Musalgaon",
                                "problem_description": "Installment pending",
                                "registered": True,
                                "pending_installment": "18",
                            }
                        },
                    ),
                ],
            ),
            LLMResponse(text="", tool_calls=[]),
            LLMResponse(text="", tool_calls=[ToolCall("3", "confirm_and_register", {"confirmed": True})]),
        ]
    )

    tel = MockTelephonyProvider()
    with client.websocket_connect("/ws/voice?caller_id=+919822001122&lang=mr") as ws:
        # 1. Greeting frame arrives on connect
        greeting_raw = ws.receive_text()
        greeting_parsed = tel.parse_stream_event(greeting_raw)
        assert greeting_parsed["event"] == "media"
        assert "मराठी" in greeting_parsed["audio"].decode("utf-8")

        # 2. Speak 3 turns separated by >500ms silence
        for _ in range(3):
            ws.send_text(tel.format_audio_frame(_LOUD_MULAW_FRAME, stream_id="s1"))
            ws.send_text(tel.format_audio_frame(_SILENT_MULAW_FRAME, stream_id="s1"))
            reply_raw = ws.receive_text()
            reply_parsed = tel.parse_stream_event(reply_raw)
            assert reply_parsed["event"] == "media"

        final_spoken = reply_parsed["audio"].decode("utf-8")
        assert re.search(r"KS-\d{4}-\d{6}", final_spoken)
        assert "2 0 2 6" in final_spoken  # digit-grouped complaint code

        # 3. Send stop event -> closes conversation cleanly
        ws.send_text(json.dumps({"event": "stop", "streamSid": "s1"}))

    with SessionFactory() as db:
        convo = db.query(Conversation).filter_by(channel="voice").first()
        assert convo is not None
        assert convo.stage == ConversationStage.REGISTERED.value
        assert convo.ended_at is not None
        assert db.query(Complaint).count() == 1


def test_voice_ws_slow_turn_triggers_filler_phrase_and_barge_in_clear(voice_env) -> None:
    client: TestClient = voice_env["client"]
    tel = MockTelephonyProvider()

    # Override filler threshold to 10ms and use SlowMockSTT (50ms)
    app.dependency_overrides[voice_ws.get_voice_stt_dep] = lambda: SlowMockSTT()
    app.dependency_overrides[voice_ws.get_filler_threshold_dep] = lambda: 0.01
    voice_env["llm_holder"]["llm"] = ScriptedVoiceLLM(
        [LLMResponse(text="कृपया तुमचे गाव सांगा.", tool_calls=[])]
    )

    with client.websocket_connect("/ws/voice?caller_id=+919833001122&lang=mr") as ws:
        # Read greeting
        _ = ws.receive_text()

        # Trigger utterance -> should receive filler first, then actual reply
        ws.send_text(tel.format_audio_frame(_LOUD_MULAW_FRAME, stream_id="s2"))
        ws.send_text(tel.format_audio_frame(_SILENT_MULAW_FRAME, stream_id="s2"))

        first_msg = tel.parse_stream_event(ws.receive_text())
        second_msg = tel.parse_stream_event(ws.receive_text())
        assert "एक मिनिट" in first_msg["audio"].decode("utf-8")
        assert "गाव" in second_msg["audio"].decode("utf-8")

        ws.send_text(json.dumps({"event": "stop", "streamSid": "s2"}))


def test_voice_ws_barge_in_cancels_tts_and_emits_clear(voice_env) -> None:
    client: TestClient = voice_env["client"]
    tel = MockTelephonyProvider()

    class LongTTS(TTSProvider):
        def synthesize(self, text: str, lang: str = "mr") -> bytes:
            # 16,000 bytes -> 10 chunks of 1,600 bytes so playback task stays active briefly
            return b"X" * 16000

    app.dependency_overrides[voice_ws.get_voice_tts_dep] = lambda: LongTTS()

    with client.websocket_connect("/ws/voice?caller_id=+919844001122&lang=mr") as ws:
        # Send loud speech immediately to barge in on the multi-chunk greeting TTS
        ws.send_text(tel.format_audio_frame(_LOUD_MULAW_FRAME, stream_id="s3"))
        saw_clear = False
        for _ in range(15):
            raw = ws.receive_text()
            parsed = tel.parse_stream_event(raw)
            if parsed.get("event") == "clear":
                saw_clear = True
                break
        assert saw_clear is True
        ws.send_text(json.dumps({"event": "stop", "streamSid": "s3"}))


def test_telephony_adapters_and_spoken_code_formatting(monkeypatch) -> None:
    tw = TwilioTelephonyProvider(account_sid="", auth_token="")
    start = tw.parse_stream_event(
        json.dumps(
            {
                "event": "start",
                "streamSid": "MZ1",
                "start": {"callSid": "CA1", "customParameters": {"from": "+919800000001"}},
            }
        )
    )
    assert start["caller_id"] == "+919800000001"
    assert json.loads(tw.format_clear_frame("MZ1"))["event"] == "clear"

    ex = ExotelTelephonyProvider()
    ex_media = ex.parse_stream_event(
        json.dumps({"event": "media", "stream_sid": "EX1", "media": {"payload": base64.b64encode(b"abc").decode()}})
    )
    assert ex_media["audio"] == b"abc"

    monkeypatch.setenv("TELEPHONY_PROVIDER", "twilio")
    assert isinstance(get_telephony_provider(), TwilioTelephonyProvider)
    monkeypatch.setenv("TELEPHONY_PROVIDER", "exotel")
    assert isinstance(get_telephony_provider(), ExotelTelephonyProvider)

    spoken = format_spoken_code_reply(
        "Registered KS-2026-000042.",
        [{"tool": "confirm_and_register", "registered": True, "complaint_code": "KS-2026-000042"}],
        "en",
    )
    assert "K S, 2 0 2 6, 0 0 0, 0 4 2" in spoken


def _make_sine_wav(sample_rate: int = 22050, duration_ms: int = 200) -> bytes:
    buf = io.BytesIO()
    n_frames = int(sample_rate * duration_ms / 1000)
    frames = bytearray()
    for i in range(n_frames):
        val = int(12000 * math.sin(2.0 * math.pi * 440.0 * i / sample_rate))
        frames.extend(struct.pack("<h", val))
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _twilio_sig(url: str, params: dict[str, str], token: str) -> str:
    data = url + "".join(f"{k}{v}" for k, v in sorted(params.items()))
    digest = hmac.new(token.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def test_convert_tts_wav_to_raw_mulaw_8k_and_vad_on_real_sine_mulaw() -> None:
    wav_22k = _make_sine_wav(sample_rate=22050, duration_ms=200)
    mulaw_raw = convert_to_mulaw_8k_raw(wav_22k)
    assert not mulaw_raw.startswith(b"RIFF")
    assert 1500 <= len(mulaw_raw) <= 1700  # ~1600 bytes for 200ms @ 8kHz

    vad = VoiceActivityDetector(silence_ms=500)
    started, utt1 = vad.process_frame(mulaw_raw)
    assert started is True
    assert utt1 is None
    _, utt2 = vad.process_frame(_SILENT_MULAW_FRAME)
    assert utt2 is not None


def test_twilio_ws_waits_for_start_streams_raw_mulaw_and_validates_twiml_sig(voice_env, monkeypatch) -> None:
    client: TestClient = voice_env["client"]
    SessionFactory = voice_env["SessionFactory"]
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "twilio-secret-token")

    class RealWavTTS(TTSProvider):
        def synthesize(self, text: str, lang: str = "mr") -> bytes:
            return _make_sine_wav(sample_rate=22050, duration_ms=200)

    tw = TwilioTelephonyProvider(account_sid="AC1", auth_token="twilio-secret-token")
    app.dependency_overrides[voice_ws.get_voice_telephony_dep] = lambda: tw
    app.dependency_overrides[voice_ws.get_voice_tts_dep] = lambda: RealWavTTS()

    # TwiML signature check
    params = {"From": "+919876500001"}
    bad_twiml = client.post("/webhooks/voice/twiml?lang=hi", data=params, headers={"Host": "demo.trycloudflare.com"})
    assert bad_twiml.status_code == 403

    good_sig = _twilio_sig("https://demo.trycloudflare.com/webhooks/voice/twiml?lang=hi", params, "twilio-secret-token")
    ok_twiml = client.post(
        "/webhooks/voice/twiml?lang=hi",
        data=params,
        headers={"Host": "demo.trycloudflare.com", "X-Forwarded-Proto": "https", "X-Twilio-Signature": good_sig},
    )
    assert ok_twiml.status_code == 200
    assert '<Stream url="wss://demo.trycloudflare.com/ws/voice">' in ok_twiml.text
    assert '<Parameter name="from" value="+919876500001" />' in ok_twiml.text
    assert '<Parameter name="lang" value="hi" />' in ok_twiml.text

    # WebSocket waits for Twilio 'start' event so greeting carries real streamSid and caller_id
    with client.websocket_connect("/ws/voice") as ws:
        ws.send_text(json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}))
        ws.send_text(
            json.dumps(
                {
                    "event": "start",
                    "streamSid": "MZ999888",
                    "start": {
                        "streamSid": "MZ999888",
                        "callSid": "CA777",
                        "customParameters": {"from": "+919876500001", "lang": "hi"},
                    },
                }
            )
        )
        greeting_raw = ws.receive_text()
        greeting_msg = json.loads(greeting_raw)
        assert greeting_msg["event"] == "media"
        assert greeting_msg["streamSid"] == "MZ999888"
        payload_bytes = base64.b64decode(greeting_msg["media"]["payload"])
        assert not payload_bytes.startswith(b"RIFF")
        assert 1500 <= len(payload_bytes) <= 1700
        ws.send_text(json.dumps({"event": "stop", "streamSid": "MZ999888"}))

    with SessionFactory() as db:
        convo = db.query(Conversation).filter_by(channel="voice").first()
        assert convo is not None
        assert convo.lang == "hi"
        assert convo.farmer.phone == "+919876500001"
        assert convo.ended_at is not None
