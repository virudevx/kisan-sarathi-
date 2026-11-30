"""WebSocket telephony media-stream endpoint with VAD, barge-in, filler audio, and TTS."""

import asyncio
from collections.abc import Callable
import contextlib
import logging
import os
import time
from typing import Any
from urllib.parse import quote
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.voice_vad import VoiceActivityDetector, format_spoken_code_reply
from api.whatsapp import mask_phone
from app.config import settings
from app.db import SessionLocal
from app.models import Conversation, Farmer, Message, MessageRole, utcnow
from app.security import resolve_public_url, verify_twilio_signature
from engine.conversation import handle_turn
from engine.state import ConversationStage
from providers.audio import convert_to_mulaw_8k_raw
from providers.base import LLMProvider, STTProvider, TelephonyProvider, TTSProvider
from providers.factory import (
    get_llm_provider,
    get_stt_provider,
    get_telephony_provider,
    get_tts_provider,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["voice"])

_GREETINGS = {
    "mr": "नमस्कार, किसान साथीमध्ये आपले स्वागत आहे. तुम्ही मराठी, हिंदी किंवा इंग्रजीमध्ये तुमची समस्या सांगू शकता.",
    "hi": "नमस्कार, किसान साथी में आपका स्वागत है। आप मराठी, हिंदी या अंग्रेज़ी में अपनी समस्या बता सकते हैं।",
    "en": "Welcome to Kisan Saathi. Please speak in Marathi, Hindi, or English to tell me your problem.",
}

_FILLER_PHRASES = {
    "mr": "जी, एक मिनिट.",
    "hi": "जी, एक मिनट।",
    "en": "One moment please.",
}

_STT_RETRY_PROMPTS = {
    "mr": "मला तुमचा आवाज स्पष्ट ऐकू आला नाही, कृपया पुन्हा एकदा सांगा.",
    "hi": "मुझे आपकी आवाज़ साफ़ सुनाई नहीं दी, कृपया एक बार फिर बताएं।",
    "en": "Sorry, I did not catch that clearly. Could you please repeat?",
}


def get_voice_session_factory() -> Callable[[], Session]:
    return SessionLocal


def get_voice_stt_dep() -> STTProvider:
    return get_stt_provider()


def get_voice_tts_dep() -> TTSProvider:
    return get_tts_provider()


def get_voice_llm_dep() -> LLMProvider:
    return get_llm_provider()


def get_voice_telephony_dep() -> TelephonyProvider:
    return get_telephony_provider()


def get_filler_threshold_dep() -> float:
    return float(settings.VOICE_FILLER_THRESHOLD_SECONDS)


def _ensure_voice_session(
    session_factory: Callable[[], Session],
    caller_phone: str,
    default_lang: str,
) -> tuple[int, int]:
    normalized = caller_phone if caller_phone.startswith("+") else f"+{caller_phone}"
    with session_factory() as db:
        farmer = db.scalar(select(Farmer).where(Farmer.phone == normalized))
        if farmer is None:
            farmer = Farmer(phone=normalized, preferred_lang=default_lang)
            db.add(farmer)
            db.flush()
        convo = Conversation(
            farmer_id=farmer.id,
            channel="voice",
            lang=default_lang,
            stage=ConversationStage.GREETING.value,
        )
        db.add(convo)
        db.commit()
        return farmer.id, convo.id


async def _stream_tts_audio(
    websocket: WebSocket,
    telephony: TelephonyProvider,
    tts: TTSProvider,
    text: str,
    lang: str,
    stream_id: str | None,
    chunk_size: int = 1600,
    playback_state: dict[str, float] | None = None,
) -> None:
    audio_bytes = await asyncio.to_thread(tts.synthesize, text, lang)
    if not audio_bytes:
        return
    requires_mulaw = bool(getattr(telephony, "requires_mulaw_8k", False))
    if requires_mulaw:
        audio_bytes = await asyncio.to_thread(convert_to_mulaw_8k_raw, audio_bytes)
        if playback_state is not None:
            playback_state["playing_until"] = time.monotonic() + (len(audio_bytes) / 8000.0)
    for idx in range(0, len(audio_bytes), chunk_size):
        chunk = audio_bytes[idx : idx + chunk_size]
        frame = telephony.format_audio_frame(chunk, stream_id=stream_id)
        await websocket.send_text(frame)
        await asyncio.sleep(0)


@router.api_route("/webhooks/voice/twiml", methods=["GET", "POST"])
async def twilio_voice_twiml(request: Request, lang: str = "mr") -> Response:
    """Return TwiML instructing Twilio to connect the voice call to WS /ws/voice."""
    if lang not in {"mr", "hi", "en"}:
        lang = "mr"
    caller = ""
    form_params: dict[str, str] = {}
    if request.method == "POST":
        try:
            form = await request.form()
            form_params = {str(k): str(v) for k, v in form.items()}
            caller = form_params.get("From", "").strip()
        except Exception:
            caller = ""

    auth_token = os.getenv("TWILIO_AUTH_TOKEN", settings.TWILIO_AUTH_TOKEN).strip()
    if auth_token:
        sig = request.headers.get("X-Twilio-Signature")
        public_url = resolve_public_url(
            request,
            os.getenv("PUBLIC_BASE_URL", settings.PUBLIC_BASE_URL),
        )
        if not verify_twilio_signature(public_url, form_params, sig, auth_token):
            raise HTTPException(status_code=403, detail="Invalid Twilio signature")

    public_base = os.getenv("PUBLIC_BASE_URL", settings.PUBLIC_BASE_URL).strip().rstrip("/")
    if public_base:
        ws_base = public_base.replace("https://", "wss://").replace("http://", "ws://")
    else:
        resolved = resolve_public_url(request, "")
        http_origin = resolved.split(request.url.path, 1)[0]
        ws_base = http_origin.replace("https://", "wss://").replace("http://", "ws://")

    stream_url = f"{ws_base}/ws/voice"
    params_xml = [f'      <Parameter name="lang" value="{xml_escape(lang)}" />']
    if caller:
        params_xml.insert(0, f'      <Parameter name="from" value="{xml_escape(caller)}" />')
    inner_params = "\n".join(params_xml)
    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Response>\n"
        "  <Connect>\n"
        f'    <Stream url="{xml_escape(stream_url)}">\n'
        f"{inner_params}\n"
        "    </Stream>\n"
        "  </Connect>\n"
        "</Response>\n"
    )
    return Response(content=twiml, media_type="application/xml")


@router.websocket("/ws/voice")
async def voice_stream_ws(
    websocket: WebSocket,
    session_factory: Callable[[], Session] = Depends(get_voice_session_factory),
    stt: STTProvider = Depends(get_voice_stt_dep),
    tts: TTSProvider = Depends(get_voice_tts_dep),
    llm: LLMProvider = Depends(get_voice_llm_dep),
    telephony: TelephonyProvider = Depends(get_voice_telephony_dep),
    filler_threshold: float = Depends(get_filler_threshold_dep),
) -> None:
    """Handle real-time telephony WebSocket audio streams with VAD and barge-in."""
    await websocket.accept()

    caller_id = websocket.query_params.get("caller_id") or "+910000000000"
    default_lang = websocket.query_params.get("lang") or "mr"
    if default_lang not in {"mr", "hi", "en"}:
        default_lang = "mr"

    stream_id: str | None = websocket.query_params.get("stream_id")
    farmer_id: int | None = None
    convo_id: int | None = None
    lang_locked = False
    active_lang = default_lang

    vad = VoiceActivityDetector(silence_ms=500)
    tts_task: asyncio.Task[None] | None = None
    playback_state: dict[str, float] = {"playing_until": 0.0}
    greeting_sent = False

    async def cancel_tts_for_barge_in() -> None:
        nonlocal tts_task
        task_active = tts_task is not None and not tts_task.done()
        buffer_active = time.monotonic() < playback_state["playing_until"]
        if task_active or buffer_active:
            if tts_task is not None and not tts_task.done():
                tts_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await tts_task
            tts_task = None
            playback_state["playing_until"] = 0.0
            clear_fn = getattr(telephony, "format_clear_frame", None)
            if callable(clear_fn):
                await websocket.send_text(clear_fn(stream_id))
            else:
                await websocket.send_json({"event": "clear", "streamSid": stream_id or ""})

    def ensure_started(caller: str) -> None:
        nonlocal farmer_id, convo_id
        if convo_id is None:
            farmer_id, convo_id = _ensure_voice_session(session_factory, caller, active_lang)
            logger.info("Voice call started convo=%s caller=%s", convo_id, mask_phone(caller))

    def start_tts(text: str, lang: str) -> None:
        nonlocal tts_task
        tts_task = asyncio.create_task(
            _stream_tts_audio(
                websocket,
                telephony,
                tts,
                text,
                lang,
                stream_id,
                playback_state=playback_state,
            )
        )

    async def handle_utterance(utterance_bytes: bytes) -> None:
        nonlocal active_lang, lang_locked
        ensure_started(caller_id)
        assert convo_id is not None

        t0 = time.perf_counter()

        async def _run_stt_and_engine() -> tuple[dict[str, Any] | None, str]:
            nonlocal active_lang, lang_locked
            stt_res = await asyncio.to_thread(
                stt.transcribe,
                utterance_bytes,
                "audio/mulaw",
                active_lang if lang_locked else None,
            )
            transcript = str(stt_res.get("text", "")).strip()
            confidence = float(stt_res.get("confidence", 0.0))
            if not transcript or confidence < 0.35:
                return None, _STT_RETRY_PROMPTS.get(active_lang, _STT_RETRY_PROMPTS["en"])

            if not lang_locked:
                detected_lang = str(stt_res.get("lang") or active_lang).lower()
                if detected_lang in {"mr", "hi", "en"}:
                    active_lang = detected_lang
                lang_locked = True
                with session_factory() as db:
                    c_row = db.get(Conversation, convo_id)
                    if c_row:
                        c_row.lang = active_lang
                        if c_row.farmer:
                            c_row.farmer.preferred_lang = active_lang
                        db.commit()

            def _engine_call() -> dict[str, Any]:
                with session_factory() as db:
                    return handle_turn(
                        convo_id,
                        text=transcript,
                        db=db,
                        llm=llm,
                        stt_confidence=confidence,
                    )

            engine_res = await asyncio.to_thread(_engine_call)
            return engine_res, engine_res["reply_text"]

        engine_task = asyncio.create_task(_run_stt_and_engine())
        filler_sent = False
        try:
            engine_res, reply_text = await asyncio.wait_for(
                asyncio.shield(engine_task), timeout=filler_threshold
            )
        except asyncio.TimeoutError:
            filler_sent = True
            filler_text = _FILLER_PHRASES.get(active_lang, _FILLER_PHRASES["en"])
            await _stream_tts_audio(websocket, telephony, tts, filler_text, active_lang, stream_id)
            engine_res, reply_text = await engine_task

        if engine_res is not None:
            spoken_text = format_spoken_code_reply(reply_text, engine_res["actions"], active_lang)
        else:
            spoken_text = reply_text

        latency_ms = (time.perf_counter() - t0) * 1000.0
        logger.info(
            "Voice turn completed convo=%s latency_ms=%.1f filler=%s",
            convo_id,
            latency_ms,
            filler_sent,
        )
        start_tts(spoken_text, active_lang)

    # Send greeting immediately for mock/direct streams; wait for 'start' on Twilio/Exotel so streamSid is known
    if not getattr(telephony, "requires_start_event", False):
        ensure_started(caller_id)
        start_tts(_GREETINGS[active_lang], active_lang)
        greeting_sent = True

    try:
        while True:
            raw_msg = await websocket.receive()
            if raw_msg["type"] == "websocket.disconnect":
                break
            payload: str | bytes | None = raw_msg.get("text")
            if payload is None:
                payload = raw_msg.get("bytes")
            if payload is None:
                continue

            parsed = telephony.parse_stream_event(payload)
            event_type = parsed.get("event")

            if event_type == "start":
                stream_id = parsed.get("stream_id") or stream_id
                if parsed.get("caller_id"):
                    caller_id = str(parsed["caller_id"])
                if parsed.get("lang") in {"mr", "hi", "en"}:
                    active_lang = str(parsed["lang"])
                ensure_started(caller_id)
                if not greeting_sent:
                    start_tts(_GREETINGS[active_lang], active_lang)
                    greeting_sent = True

            elif event_type == "media":
                audio_chunk = parsed.get("audio") or b""
                speech_started, utterance = vad.process_frame(audio_chunk)
                if speech_started:
                    await cancel_tts_for_barge_in()
                if utterance is not None:
                    await handle_utterance(utterance)

            elif event_type == "stop":
                trailing = vad.flush()
                if trailing is not None:
                    await handle_utterance(trailing)
                break

    except WebSocketDisconnect:
        pass
    finally:
        if tts_task is not None and not tts_task.done():
            tts_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tts_task
        if convo_id is not None:
            with session_factory() as db:
                c_row = db.get(Conversation, convo_id)
                if c_row and c_row.ended_at is None:
                    c_row.ended_at = utcnow()
                    db.commit()
