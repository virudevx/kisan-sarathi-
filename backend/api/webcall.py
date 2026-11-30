"""Browser voice widget, online grievance chat/evidence upload, and direct farmer registration APIs."""

import base64
from collections.abc import Callable
import logging
import mimetypes
import os
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import quote
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.voice_vad import format_spoken_code_reply
from api.whatsapp import mask_phone
from app.config import settings
from app.db import get_db
from app.models import (
    ComplaintCategory,
    ComplaintStatus,
    Conversation,
    Evidence,
    Farmer,
    UrgencyLevel,
    utcnow,
)
from app.security import enforce_phone_rate_limit, validate_upload
from app.storage import read_local_bytes, upload_bytes, verify_local_token
from engine.conversation import _format_completion_message, handle_turn
from engine.state import ConversationStage
from providers.base import LLMProvider, MessagingProvider, STTProvider, TTSProvider
from providers.factory import (
    get_llm_provider,
    get_messaging_provider,
    get_stt_provider,
    get_tts_provider,
)
from services.complaints import create_complaint
from services.docs import finalize_complaint
from services.routing import get_category_schema, get_routing
from services.status import STATUS_MEANINGS

logger = logging.getLogger(__name__)

router = APIRouter(tags=["webcall"])

_WEBCALL_REPEAT_PROMPTS = {
    "mr": "मला आवाज स्पष्ट ऐकू आला नाही, कृपया पुन्हा एकदा बोला.",
    "hi": "मुझे आपकी आवाज़ साफ़ सुनाई नहीं दी, कृपया फिर से बोलें।",
    "en": "I could not hear that clearly. Please speak again.",
}


def get_webcall_stt_dep() -> STTProvider:
    return get_stt_provider()


def get_webcall_tts_dep() -> TTSProvider:
    return get_tts_provider()


def get_webcall_llm_dep() -> LLMProvider:
    return get_llm_provider()


def get_webcall_storage_dep() -> Callable[[str, bytes, str], str]:
    return upload_bytes


def get_webcall_messaging_dep() -> MessagingProvider | None:
    provider = os.getenv("MESSAGING_PROVIDER", settings.MESSAGING_PROVIDER).strip().lower()
    if provider in {"meta", "twilio"}:
        return get_messaging_provider(provider)
    return None


def _normalize_web_phone(phone: str) -> str:
    cleaned = re.sub(r"[\s()-]+", "", phone.strip())
    return cleaned if cleaned.startswith("+") else f"+{cleaned}"


def _get_or_create_web_farmer_and_convo(
    db: Session,
    *,
    phone: str,
    lang_hint: str | None = None,
    conversation_id: int | None = None,
) -> tuple[Farmer, Conversation]:
    normalized_phone = _normalize_web_phone(phone)
    if len(re.sub(r"\D", "", normalized_phone)) < 10:
        raise HTTPException(status_code=400, detail="Please enter a valid 10+ digit mobile number.")

    farmer = db.scalar(select(Farmer).where(Farmer.phone == normalized_phone))
    if farmer is None:
        farmer = Farmer(phone=normalized_phone, preferred_lang=lang_hint or "mr")
        db.add(farmer)
        db.flush()

    convo: Conversation | None = None
    if conversation_id is not None:
        convo = db.get(Conversation, conversation_id)
        if convo is None or convo.farmer_id != farmer.id:
            raise HTTPException(status_code=404, detail="Conversation not found for this phone")

    if convo is None or convo.stage == ConversationStage.REGISTERED.value or convo.ended_at is not None:
        convo = Conversation(
            farmer_id=farmer.id,
            channel="web",
            lang=lang_hint or farmer.preferred_lang or "mr",
            stage=ConversationStage.GREETING.value,
        )
        db.add(convo)
        db.commit()
        db.refresh(convo)

    return farmer, convo


def _send_whatsapp_best_effort(
    messaging: MessagingProvider | None,
    phone: str,
    message_text: str,
) -> tuple[bool, str | None]:
    if messaging is None or not message_text:
        return False, "WhatsApp provider is not enabled"
    try:
        messaging.send_text(phone, message_text)
        return True, None
    except Exception as exc:
        logger.warning("Best-effort WhatsApp notification failed for %s: %s", mask_phone(phone), exc)
        return False, str(exc)


def _maybe_notify_registered_on_whatsapp(
    messaging: MessagingProvider | None,
    phone: str,
    actions: list[dict[str, Any]],
    reply_text: str,
) -> tuple[bool, str | None]:
    registered = any(a.get("tool") == "confirm_and_register" and a.get("registered") for a in (actions or []))
    if not registered:
        return False, None
    return _send_whatsapp_best_effort(messaging, phone, reply_text)


def _resolve_call_html_path() -> Path | None:
    candidates = [
        Path(__file__).resolve().parents[2] / "admin-ui" / "public" / "call.html",
        Path("/app/admin-ui/public/call.html"),
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


@router.get("/call", response_class=HTMLResponse)
def webcall_widget_page() -> HTMLResponse:
    """Serve the minimal browser Call Kisan Saathi widget."""
    html_path = _resolve_call_html_path()
    if html_path is None:
        raise HTTPException(status_code=404, detail="call.html widget not found")
    return HTMLResponse(content=html_path.read_text(encoding="utf-8"))


class WebChatTurnRequest(BaseModel):
    phone: str = Field(..., min_length=6)
    text: str = Field(..., min_length=1)
    conversation_id: int | None = None
    lang_hint: str | None = None


@router.get("/api/public/config")
def get_public_channel_config() -> dict[str, Any]:
    """Return non-secret public channel configuration for Phone Dialer and WhatsApp UI links."""
    call_num = (
        os.getenv("PUBLIC_CALL_NUMBER", settings.PUBLIC_CALL_NUMBER).strip()
        or os.getenv("TWILIO_PHONE_NUMBER", settings.TWILIO_PHONE_NUMBER).strip()
    )
    wa_num = (
        os.getenv("PUBLIC_WHATSAPP_NUMBER", settings.PUBLIC_WHATSAPP_NUMBER).strip()
        or os.getenv("TWILIO_WHATSAPP_NUMBER", settings.TWILIO_WHATSAPP_NUMBER).strip()
    )
    wa_digits = "".join(ch for ch in wa_num if ch.isdigit())
    wa_sandbox_join = os.getenv(
        "TWILIO_WHATSAPP_SANDBOX_JOIN", settings.TWILIO_WHATSAPP_SANDBOX_JOIN
    ).strip()
    messaging_provider = os.getenv("MESSAGING_PROVIDER", settings.MESSAGING_PROVIDER).strip().lower()
    prefill = quote("नमस्कार, मला माझी शेतीविषयक तक्रार नोंदवायची आहे.")
    return {
        "call_number": call_num or None,
        "tel_url": f"tel:{call_num}" if call_num else None,
        "whatsapp_number": wa_num or None,
        "whatsapp_url": f"https://wa.me/{wa_digits}?text={prefill}" if wa_digits else None,
        "whatsapp_sandbox_join": wa_sandbox_join or None,
        "whatsapp_sandbox_join_url": (
            f"https://wa.me/{wa_digits}?text={quote(wa_sandbox_join)}"
            if (wa_digits and wa_sandbox_join)
            else None
        ),
        "whatsapp_enabled": messaging_provider in {"meta", "twilio"},
        "llm_provider": os.getenv("LLM_PROVIDER", settings.LLM_PROVIDER).strip().lower(),
        "stt_provider": os.getenv("STT_PROVIDER", settings.STT_PROVIDER).strip().lower(),
        "tts_provider": os.getenv("TTS_PROVIDER", settings.TTS_PROVIDER).strip().lower(),
        "messaging_provider": messaging_provider,
    }


@router.get("/api/evidence/local")
def get_local_signed_evidence(
    key: str = Query(...),
    exp: int = Query(...),
    sig: str = Query(...),
) -> Response:
    """Serve local fallback evidence files only when HMAC signature and expiry are valid."""
    if not verify_local_token(key, exp, sig):
        raise HTTPException(status_code=403, detail="Invalid or expired evidence signature")
    try:
        data = read_local_bytes(key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Evidence file not found") from exc
    mime, _ = mimetypes.guess_type(key)
    return Response(content=data, media_type=mime or "application/octet-stream")


@router.post("/api/webchat/turn")
def webchat_turn(
    body: WebChatTurnRequest,
    db: Session = Depends(get_db),
    llm: LLMProvider = Depends(get_webcall_llm_dep),
    messaging: MessagingProvider | None = Depends(get_webcall_messaging_dep),
) -> dict[str, Any]:
    """Process one web text-chat turn through the conversation engine."""
    enforce_phone_rate_limit(body.phone)
    farmer, convo = _get_or_create_web_farmer_and_convo(
        db,
        phone=body.phone,
        lang_hint=body.lang_hint,
        conversation_id=body.conversation_id,
    )

    res = handle_turn(convo.id, text=body.text, db=db, llm=llm)
    db.refresh(convo)
    wa_sent, wa_err = _maybe_notify_registered_on_whatsapp(
        messaging,
        farmer.phone,
        res["actions"],
        res["reply_text"],
    )
    return {
        "conversation_id": convo.id,
        "lang": convo.lang,
        "reply_text": res["reply_text"],
        "stage": res["stage"],
        "actions": res["actions"],
        "whatsapp_notified": wa_sent,
        "whatsapp_error": wa_err,
    }


@router.post("/api/webchat/evidence")
async def webchat_upload_evidence(
    file: UploadFile = File(...),
    phone: str = Form(...),
    conversation_id: int | None = Form(default=None),
    lang_hint: str | None = Form(default=None),
    caption: str | None = Form(default=None),
    db: Session = Depends(get_db),
    llm: LLMProvider = Depends(get_webcall_llm_dep),
    upload_fn: Callable[[str, bytes, str], str] = Depends(get_webcall_storage_dep),
    messaging: MessagingProvider | None = Depends(get_webcall_messaging_dep),
) -> dict[str, Any]:
    """Upload a photo or PDF from the online chat widget and attach it to the conversation."""
    enforce_phone_rate_limit(phone)
    file_bytes = await file.read()
    mime = (file.content_type or "application/octet-stream").split(";")[0].strip().lower()
    filename = Path(file.filename or f"upload_{uuid.uuid4().hex[:8]}").name
    is_pdf = "pdf" in mime or filename.lower().endswith(".pdf")
    validate_upload(file_bytes, mime, category="document" if is_pdf else "image")

    farmer, convo = _get_or_create_web_farmer_and_convo(
        db,
        phone=phone,
        lang_hint=lang_hint,
        conversation_id=conversation_id,
    )
    kind = "pdf" if is_pdf else "photo"
    storage_key = f"evidence/web_conv_{convo.id}/{uuid.uuid4().hex}_{filename}"
    upload_fn(storage_key, file_bytes, mime)

    ev = Evidence(
        complaint_id=None,
        conversation_id=convo.id,
        kind=kind,
        storage_key=storage_key,
        mime=mime,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)

    turn_text = (caption or "").strip() or f"[Uploaded {kind}: {filename}]"
    res = handle_turn(
        convo.id,
        text=turn_text,
        media={"media_id": str(ev.id), "storage_key": storage_key, "kind": kind},
        db=db,
        llm=llm,
    )
    db.refresh(convo)
    wa_sent, wa_err = _maybe_notify_registered_on_whatsapp(
        messaging,
        farmer.phone,
        res["actions"],
        res["reply_text"],
    )
    return {
        "conversation_id": convo.id,
        "lang": convo.lang,
        "reply_text": res["reply_text"],
        "stage": res["stage"],
        "actions": res["actions"],
        "evidence_id": ev.id,
        "evidence_kind": kind,
        "filename": filename,
        "whatsapp_notified": wa_sent,
        "whatsapp_error": wa_err,
    }


@router.post("/api/complaints/direct")
async def direct_register_complaint(
    phone: str = Form(...),
    farmer_name: str = Form(...),
    village: str = Form(...),
    taluka: str = Form(...),
    district: str = Form(...),
    category: str = Form(...),
    description: str = Form(...),
    lang: str = Form(default="mr"),
    urgency: str = Form(default="MEDIUM"),
    extra_detail: str = Form(default=""),
    send_whatsapp: bool = Form(default=True),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
    upload_fn: Callable[[str, bytes, str], str] = Depends(get_webcall_storage_dep),
    messaging: MessagingProvider | None = Depends(get_webcall_messaging_dep),
) -> dict[str, Any]:
    """Directly register a structured complaint on behalf of a farmer in REGISTERED_INTERNAL status."""
    enforce_phone_rate_limit(phone)
    normalized_phone = _normalize_web_phone(phone)
    if len(re.sub(r"\D", "", normalized_phone)) < 10:
        raise HTTPException(status_code=400, detail="Please enter a valid 10+ digit farmer mobile number.")

    cat_upper = category.strip().upper()
    if cat_upper not in {c.value for c in ComplaintCategory}:
        raise HTTPException(status_code=400, detail=f"Unsupported category: {category}")
    get_category_schema(cat_upper)

    urgency_upper = urgency.strip().upper()
    if urgency_upper not in {u.value for u in UrgencyLevel}:
        urgency_upper = UrgencyLevel.MEDIUM.value

    clean_lang = lang.strip().lower() if lang.strip().lower() in {"mr", "hi", "en"} else "mr"
    clean_desc = description.strip()
    if len(clean_desc) < 5:
        raise HTTPException(status_code=400, detail="Please provide a clear description of the grievance.")

    validated_uploads: list[tuple[bytes, str, str, str]] = []
    for up in files:
        data = await up.read()
        if not data:
            continue
        mime = (up.content_type or "application/octet-stream").split(";")[0].strip().lower()
        filename = Path(up.filename or f"evidence_{uuid.uuid4().hex[:8]}").name
        is_pdf = "pdf" in mime or filename.lower().endswith(".pdf")
        validate_upload(data, mime, category="document" if is_pdf else "image")
        validated_uploads.append((data, mime, "pdf" if is_pdf else "photo", filename))

    farmer = db.scalar(select(Farmer).where(Farmer.phone == normalized_phone))
    if farmer is None:
        farmer = Farmer(
            phone=normalized_phone,
            name=farmer_name.strip(),
            preferred_lang=clean_lang,
            village=village.strip(),
            taluka=taluka.strip(),
            district=district.strip(),
        )
        db.add(farmer)
        db.flush()
    else:
        if farmer_name.strip():
            farmer.name = farmer_name.strip()
        if village.strip():
            farmer.village = village.strip()
        if taluka.strip():
            farmer.taluka = taluka.strip()
        if district.strip():
            farmer.district = district.strip()
        farmer.preferred_lang = clean_lang

    convo = Conversation(
        farmer_id=farmer.id,
        channel="web",
        lang=clean_lang,
        category=cat_upper,
        stage=ConversationStage.REGISTERED.value,
        ended_at=utcnow(),
    )
    slots: dict[str, Any] = {
        "farmer_name": farmer_name.strip(),
        "village": village.strip(),
        "taluka": taluka.strip(),
        "district": district.strip(),
        "problem_description": clean_desc,
    }
    if extra_detail.strip():
        slots["additional_details"] = extra_detail.strip()
    convo.slots = slots
    db.add(convo)
    db.flush()

    routing = get_routing(cat_upper)
    channels_payload = {
        "primary": routing.primary_channel.model_dump(),
        "secondary": [c.model_dump() for c in routing.secondary_channels],
    }
    complaint = create_complaint(
        db,
        farmer=farmer,
        conversation=convo,
        category=cat_upper,
        slots=slots,
        description=clean_desc,
        urgency=urgency_upper,
        channels=channels_payload,
        scheme=routing.primary_channel.name,
        commit=False,
    )

    saved_evidence: list[Evidence] = []
    for data, mime, kind, filename in validated_uploads:
        storage_key = f"evidence/direct_{complaint.code}/{uuid.uuid4().hex}_{filename}"
        upload_fn(storage_key, data, mime)
        ev = Evidence(
            complaint_id=complaint.id,
            conversation_id=convo.id,
            kind=kind,
            storage_key=storage_key,
            mime=mime,
            confirmed_by_farmer=True,
        )
        db.add(ev)
        saved_evidence.append(ev)
    db.flush()

    finalize_complaint(
        complaint,
        lang=clean_lang,
        llm=None,
        farmer=farmer,
        evidence_items=saved_evidence,
    )
    db.commit()
    db.refresh(complaint)

    wa_message, routing_advice = _format_completion_message(
        code=complaint.code,
        category_id=cat_upper,
        lang=clean_lang,
    )
    wa_sent, wa_err = (
        _send_whatsapp_best_effort(messaging, farmer.phone, wa_message)
        if send_whatsapp
        else (False, None)
    )

    return {
        "complaint_code": complaint.code,
        "status": complaint.status,
        "status_meaning": STATUS_MEANINGS.get(complaint.status, complaint.status),
        "disclaimer": "Registered with Kisan Saathi only - not yet submitted to the government.",
        "category": complaint.category,
        "scheme": complaint.scheme,
        "urgency": complaint.urgency,
        "routing": routing_advice,
        "message": wa_message,
        "evidence_count": len(saved_evidence),
        "whatsapp_notified": wa_sent,
        "whatsapp_error": wa_err,
    }


@router.post("/api/webcall/turn")
async def webcall_turn(
    audio: UploadFile = File(...),
    phone: str = Form(...),
    conversation_id: int | None = Form(default=None),
    lang_hint: str | None = Form(default=None),
    db: Session = Depends(get_db),
    stt: STTProvider = Depends(get_webcall_stt_dep),
    tts: TTSProvider = Depends(get_webcall_tts_dep),
    llm: LLMProvider = Depends(get_webcall_llm_dep),
    messaging: MessagingProvider | None = Depends(get_webcall_messaging_dep),
) -> JSONResponse:
    """Process one browser-recorded audio turn via STT -> conversation engine -> TTS."""
    t0 = time.perf_counter()
    enforce_phone_rate_limit(phone)
    audio_bytes = await audio.read()
    mime = audio.content_type or "audio/webm"
    validate_upload(audio_bytes, mime, category="audio")

    farmer, convo = _get_or_create_web_farmer_and_convo(
        db,
        phone=phone,
        lang_hint=lang_hint,
        conversation_id=conversation_id,
    )

    stt_res = stt.transcribe(audio_bytes, mime=mime, lang_hint=lang_hint or convo.lang)
    transcript = str(stt_res.get("text", "")).strip()
    confidence = float(stt_res.get("confidence", 0.0))

    if not transcript or confidence < 0.35:
        lang = convo.lang or "mr"
        reply_text = _WEBCALL_REPEAT_PROMPTS.get(lang, _WEBCALL_REPEAT_PROMPTS["en"])
        tts_bytes = tts.synthesize(reply_text, lang=lang)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return JSONResponse(
            content={
                "conversation_id": convo.id,
                "transcript": transcript,
                "stt_confidence": confidence,
                "reply_text": reply_text,
                "spoken_text": reply_text,
                "stage": convo.stage,
                "actions": [],
                "audio_base64": base64.b64encode(tts_bytes).decode("ascii"),
                "audio_mime": "audio/wav",
                "latency_ms": latency_ms,
                "whatsapp_notified": False,
                "whatsapp_error": None,
            }
        )

    engine_res = handle_turn(
        convo.id,
        text=transcript,
        db=db,
        llm=llm,
        stt_confidence=confidence,
    )
    db.refresh(convo)
    active_lang = convo.lang or "mr"
    spoken_text = format_spoken_code_reply(engine_res["reply_text"], engine_res["actions"], active_lang)
    tts_bytes = tts.synthesize(spoken_text, lang=active_lang)
    wa_sent, wa_err = _maybe_notify_registered_on_whatsapp(
        messaging,
        farmer.phone,
        engine_res["actions"],
        engine_res["reply_text"],
    )
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    logger.info(
        "Webcall turn caller=%s convo=%s stage=%s latency_ms=%.1f",
        mask_phone(farmer.phone),
        convo.id,
        engine_res["stage"],
        latency_ms,
    )

    return JSONResponse(
        content={
            "conversation_id": convo.id,
            "transcript": transcript,
            "stt_confidence": confidence,
            "reply_text": engine_res["reply_text"],
            "spoken_text": spoken_text,
            "stage": engine_res["stage"],
            "actions": engine_res["actions"],
            "audio_base64": base64.b64encode(tts_bytes).decode("ascii"),
            "audio_mime": "audio/wav",
            "latency_ms": latency_ms,
            "whatsapp_notified": wa_sent,
            "whatsapp_error": wa_err,
        }
    )
