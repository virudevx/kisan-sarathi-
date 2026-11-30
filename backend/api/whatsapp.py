"""WhatsApp webhook router (Meta Cloud API + Twilio adapter) with dedupe and background processing."""

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import os
from typing import Any
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, get_db
from app.models import (
    Conversation,
    Evidence,
    Farmer,
    Message,
    MessageRole,
    ProcessedWebhookMessage,
    utcnow,
)
from app.security import (
    enforce_phone_rate_limit,
    resolve_public_url,
    validate_upload,
    verify_twilio_signature,
)
from app.storage import upload_bytes
from engine.conversation import handle_turn
from engine.state import ConversationStage
from providers.base import LLMProvider, MessagingProvider, STTProvider
from providers.factory import get_llm_provider, get_messaging_provider, get_stt_provider

logger = logging.getLogger(__name__)

router = APIRouter(tags=["whatsapp"])

_LOW_STT_CONFIDENCE_THRESHOLD = 0.45
_MAX_WHATSAPP_CHARS = 4096

_REPEAT_PROMPTS = {
    "mr": "मला तुमचा आवाज स्पष्ट ऐकू आला नाही, कृपया पुन्हा एकदा स्पष्ट सांगा.",
    "hi": "मुझे आपकी आवाज़ साफ़ सुनाई नहीं दी, कृपया एक बार फिर से साफ़ बोलिए।",
    "en": "I could not hear your voice note clearly; please repeat it in one short message.",
}

_IMAGE_FIRST_PROMPTS = {
    "mr": "तुमचा फोटो/कागदपत्र मिळाले आहे; यामध्ये काय दाखवले आहे आणि तुमची समस्या काय आहे ते सांगा.",
    "hi": "आपकी फोटो/दस्तावेज़ मिल गया है; कृपया बताएं इसमें क्या है और आपकी क्या समस्या है।",
    "en": "I received your file; please tell me what it shows and what problem you are facing.",
}


def mask_phone(phone: str | None) -> str:
    """Mask middle digits of a phone number for admin-safe logging."""
    if not phone:
        return "***"
    cleaned = phone.strip()
    if len(cleaned) <= 4:
        return "*" * len(cleaned)
    prefix = cleaned[:3] if cleaned.startswith("+") else cleaned[:2]
    suffix = cleaned[-4:]
    masked_len = max(2, len(cleaned) - len(prefix) - len(suffix))
    return f"{prefix}{'*' * masked_len}{suffix}"


def split_message(text: str, max_len: int = _MAX_WHATSAPP_CHARS) -> list[str]:
    """Split long WhatsApp replies cleanly without breaking words when possible."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_len:
        return [cleaned]

    chunks: list[str] = []
    remaining = cleaned
    while len(remaining) > max_len:
        split_at = remaining.rfind("\n", 0, max_len)
        if split_at <= 0:
            split_at = remaining.rfind(" ", 0, max_len)
        if split_at <= 0:
            split_at = max_len
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    if remaining:
        chunks.append(remaining)
    return [c for c in chunks if c]


def verify_meta_signature(raw_body: bytes, signature_header: str | None, app_secret: str) -> bool:
    """Verify Meta X-Hub-Signature-256 HMAC header."""
    if not app_secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def get_session_factory() -> Callable[[], Session]:
    return SessionLocal


def get_messaging_dep() -> MessagingProvider:
    return get_messaging_provider()


def get_stt_dep() -> STTProvider:
    return get_stt_provider()


def get_llm_dep() -> LLMProvider:
    return get_llm_provider()


def get_storage_upload_dep() -> Callable[[str, bytes, str], str]:
    return upload_bytes


def _normalize_dt(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _get_or_create_farmer(db: Session, phone: str) -> Farmer:
    normalized = phone if phone.startswith("+") else f"+{phone}"
    farmer = db.scalar(select(Farmer).where(Farmer.phone == normalized))
    if farmer is None:
        farmer = Farmer(phone=normalized, preferred_lang="mr")
        db.add(farmer)
        db.flush()
    return farmer


def _get_or_create_open_conversation(db: Session, farmer: Farmer) -> Conversation:
    latest = db.scalar(
        select(Conversation)
        .where(
            Conversation.farmer_id == farmer.id,
            Conversation.channel == "whatsapp",
        )
        .order_by(Conversation.id.desc())
    )
    now = utcnow()
    if latest is not None and latest.ended_at is None and latest.stage != ConversationStage.REGISTERED.value:
        last_msg = db.scalar(
            select(Message)
            .where(Message.conversation_id == latest.id)
            .order_by(Message.id.desc())
        )
        last_activity = _normalize_dt(last_msg.created_at if last_msg else latest.started_at)
        if (now - last_activity) <= timedelta(hours=24):
            return latest
        latest.ended_at = now
        db.flush()

    convo = Conversation(
        farmer_id=farmer.id,
        channel="whatsapp",
        lang=farmer.preferred_lang or "mr",
        stage=ConversationStage.GREETING.value,
    )
    db.add(convo)
    db.flush()
    return convo


def _extract_meta_messages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for msg in value.get("messages", []):
                if msg.get("id") and msg.get("from"):
                    items.append(msg)
    return items


def _record_dedupe(db: Session, provider: str, message_id: str, phone: str) -> bool:
    """Return True if message_id is new and recorded; False if duplicate."""
    row = ProcessedWebhookMessage(
        provider=provider,
        message_id=message_id,
        farmer_phone=phone,
    )
    db.add(row)
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def _send_reply_chunks(messaging: MessagingProvider, to_phone: str, reply_text: str) -> None:
    for chunk in split_message(reply_text):
        messaging.send_text(to_phone, chunk)


def _process_inbound_message(
    msg: dict[str, Any],
    *,
    session_factory: Callable[[], Session],
    messaging: MessagingProvider,
    stt: STTProvider,
    llm: LLMProvider,
    upload_fn: Callable[[str, bytes, str], str],
) -> None:
    raw_from = str(msg["from"]).strip()
    phone = raw_from if raw_from.startswith("+") else f"+{raw_from}"
    msg_type = str(msg.get("type", "text")).lower()

    logger.info("Processing WhatsApp inbound type=%s from=%s", msg_type, mask_phone(phone))

    with session_factory() as db:
        farmer = _get_or_create_farmer(db, phone)
        convo = _get_or_create_open_conversation(db, farmer)
        lang = convo.lang or farmer.preferred_lang or "mr"

        reply_text: str | None = None

        if msg_type == "text":
            body = str((msg.get("text") or {}).get("body", "")).strip()
            result = handle_turn(convo.id, text=body, db=db, llm=llm)
            reply_text = result["reply_text"]

        elif msg_type == "audio":
            audio_obj = msg.get("audio") or {}
            media_id = str(audio_obj.get("id", ""))
            audio_bytes, mime = messaging.download_media(media_id)
            stt_out = stt.transcribe(audio_bytes, mime=mime, lang_hint=lang)
            transcript = str(stt_out.get("text", "")).strip()
            confidence = float(stt_out.get("confidence", 0.0))

            if not transcript or confidence < _LOW_STT_CONFIDENCE_THRESHOLD:
                db.add(
                    Message(
                        conversation_id=convo.id,
                        role=MessageRole.FARMER.value,
                        content=transcript or "[Unintelligible voice note]",
                        media_id=media_id,
                        stt_confidence=confidence,
                    )
                )
                reply_text = _REPEAT_PROMPTS.get(lang, _REPEAT_PROMPTS["en"])
                db.add(
                    Message(
                        conversation_id=convo.id,
                        role=MessageRole.ASSISTANT.value,
                        content=reply_text,
                    )
                )
                db.commit()
            else:
                result = handle_turn(
                    convo.id,
                    text=transcript,
                    media={"media_id": media_id, "kind": "audio"},
                    db=db,
                    llm=llm,
                    stt_confidence=confidence,
                )
                reply_text = result["reply_text"]

        elif msg_type in {"image", "document"}:
            media_obj = msg.get(msg_type) or {}
            media_id = str(media_obj.get("id", ""))
            caption = str(media_obj.get("caption", "")).strip()
            filename = str(media_obj.get("filename") or f"{msg_type}_{uuid.uuid4().hex[:8]}")

            file_bytes, mime = messaging.download_media(media_id)
            is_pdf = "pdf" in mime.lower() or filename.lower().endswith(".pdf")
            try:
                validate_upload(
                    file_bytes,
                    mime,
                    category="document" if is_pdf else "image",
                )
            except HTTPException:
                reply_text = {
                    "mr": "फक्त १० MB पर्यंतचे JPG/PNG फोटो किंवा १५ MB पर्यंतची PDF फाईल पाठवा.",
                    "hi": "कृपया केवल 10 MB तक की JPG/PNG फोटो या 15 MB तक की PDF फाइल भेजें।",
                    "en": "Please send a valid JPG/PNG image (max 10 MB) or PDF document (max 15 MB).",
                }.get(lang, "Please send a valid image or PDF file.")
                db.commit()
                _send_reply_chunks(messaging, phone, reply_text)
                return
            kind = "pdf" if is_pdf else ("photo" if msg_type == "image" else "other")
            storage_key = f"evidence/conv_{convo.id}/{uuid.uuid4().hex}_{filename}"
            upload_fn(storage_key, file_bytes, mime)

            ev = Evidence(
                complaint_id=None,
                conversation_id=convo.id,
                kind=kind,
                storage_key=storage_key,
                mime=mime,
            )
            db.add(ev)
            db.flush()

            if not caption and convo.stage in {
                ConversationStage.GREETING.value,
                ConversationStage.UNDERSTAND.value,
            }:
                convo.stage = ConversationStage.UNDERSTAND.value
                db.add(
                    Message(
                        conversation_id=convo.id,
                        role=MessageRole.FARMER.value,
                        content=f"[Uploaded {kind}: {filename}]",
                        media_id=media_id,
                    )
                )
                reply_text = _IMAGE_FIRST_PROMPTS.get(lang, _IMAGE_FIRST_PROMPTS["en"])
                db.add(
                    Message(
                        conversation_id=convo.id,
                        role=MessageRole.ASSISTANT.value,
                        content=reply_text,
                    )
                )
                db.commit()
            else:
                turn_text = caption or f"[Farmer uploaded {kind} file: {filename}]"
                result = handle_turn(
                    convo.id,
                    text=turn_text,
                    media={"media_id": media_id, "storage_key": storage_key, "kind": kind},
                    db=db,
                    llm=llm,
                )
                reply_text = result["reply_text"]

        else:
            reply_text = _IMAGE_FIRST_PROMPTS.get(lang, _IMAGE_FIRST_PROMPTS["en"])
            db.commit()

        # Sync preferred language if conversation language updated
        db.refresh(convo)
        if convo.lang and farmer.preferred_lang != convo.lang:
            farmer.preferred_lang = convo.lang
            db.commit()

    if reply_text:
        _send_reply_chunks(messaging, phone, reply_text)


@router.get("/webhooks/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> PlainTextResponse:
    """Meta WhatsApp Cloud API webhook verification challenge."""
    expected_token = os.getenv("WHATSAPP_VERIFY_TOKEN", settings.WHATSAPP_VERIFY_TOKEN)
    if hub_mode == "subscribe" and expected_token and hub_verify_token == expected_token:
        return PlainTextResponse(content=hub_challenge or "", status_code=200)
    raise HTTPException(status_code=403, detail="Webhook verification failed")


@router.post("/webhooks/whatsapp")
async def receive_whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    session_factory: Callable[[], Session] = Depends(get_session_factory),
    messaging: MessagingProvider = Depends(get_messaging_dep),
    stt: STTProvider = Depends(get_stt_dep),
    llm: LLMProvider = Depends(get_llm_dep),
    upload_fn: Callable[[str, bytes, str], str] = Depends(get_storage_upload_dep),
) -> JSONResponse:
    """Receive Meta WhatsApp webhook events, verify signature, dedupe, and process in background."""
    raw_body = await request.body()
    app_secret = os.getenv("WHATSAPP_APP_SECRET", settings.WHATSAPP_APP_SECRET)
    signature = request.headers.get("X-Hub-Signature-256")
    if app_secret and not verify_meta_signature(raw_body, signature, app_secret):
        logger.warning("Rejected WhatsApp webhook due to invalid X-Hub-Signature-256")
        raise HTTPException(status_code=403, detail="Invalid webhook signature")

    payload = await request.json()
    messages = _extract_meta_messages(payload)

    queued = 0
    deduped = 0
    for msg in messages:
        msg_id = str(msg["id"])
        sender = str(msg["from"])
        enforce_phone_rate_limit(sender)
        if not _record_dedupe(db, "meta", msg_id, mask_phone(sender)):
            deduped += 1
            continue
        queued += 1
        background_tasks.add_task(
            _process_inbound_message,
            msg,
            session_factory=session_factory,
            messaging=messaging,
            stt=stt,
            llm=llm,
            upload_fn=upload_fn,
        )

    return JSONResponse(status_code=200, content={"status": "accepted", "queued": queued, "deduped": deduped})


@router.post("/webhooks/whatsapp/twilio")
async def receive_twilio_whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    session_factory: Callable[[], Session] = Depends(get_session_factory),
    messaging: MessagingProvider = Depends(get_messaging_dep),
    stt: STTProvider = Depends(get_stt_dep),
    llm: LLMProvider = Depends(get_llm_dep),
    upload_fn: Callable[[str, bytes, str], str] = Depends(get_storage_upload_dep),
) -> JSONResponse:
    """Receive Twilio WhatsApp sandbox form-encoded webhook events."""
    form = await request.form()
    form_params = {str(k): str(v) for k, v in form.items()}

    auth_token = os.getenv("TWILIO_AUTH_TOKEN", settings.TWILIO_AUTH_TOKEN).strip()
    if auth_token:
        sig = request.headers.get("X-Twilio-Signature")
        public_url = resolve_public_url(
            request,
            os.getenv("PUBLIC_BASE_URL", settings.PUBLIC_BASE_URL),
        )
        if not verify_twilio_signature(public_url, form_params, sig, auth_token):
            logger.warning("Rejected Twilio WhatsApp webhook due to invalid X-Twilio-Signature")
            raise HTTPException(status_code=403, detail="Invalid Twilio signature")

    msg_sid = (form_params.get("MessageSid") or form_params.get("SmsMessageSid") or "").strip()
    raw_from = form_params.get("From", "").replace("whatsapp:", "").strip()
    body = form_params.get("Body", "").strip()
    num_media = int(form_params.get("NumMedia") or 0)

    if not msg_sid or not raw_from:
        raise HTTPException(status_code=400, detail="Missing MessageSid or From")

    enforce_phone_rate_limit(raw_from)
    if not _record_dedupe(db, "twilio", msg_sid, mask_phone(raw_from)):
        return JSONResponse(status_code=200, content={"status": "accepted", "queued": 0, "deduped": 1})

    normalized: dict[str, Any]
    if num_media > 0:
        media_url = form_params.get("MediaUrl0", "")
        media_mime = form_params.get("MediaContentType0", "").lower().split(";")[0].strip()
        ext_map = {
            "image/png": "image.png",
            "image/webp": "image.webp",
            "image/jpeg": "image.jpg",
            "image/jpg": "image.jpg",
            "application/pdf": "attachment.pdf",
        }
        if media_mime.startswith("audio/"):
            normalized = {"id": msg_sid, "from": raw_from, "type": "audio", "audio": {"id": media_url}}
        elif "pdf" in media_mime:
            normalized = {
                "id": msg_sid,
                "from": raw_from,
                "type": "document",
                "document": {"id": media_url, "caption": body, "filename": ext_map.get(media_mime, "attachment.pdf")},
            }
        else:
            normalized = {
                "id": msg_sid,
                "from": raw_from,
                "type": "image",
                "image": {"id": media_url, "caption": body, "filename": ext_map.get(media_mime, "image.jpg")},
            }
    else:
        normalized = {"id": msg_sid, "from": raw_from, "type": "text", "text": {"body": body}}

    background_tasks.add_task(
        _process_inbound_message,
        normalized,
        session_factory=session_factory,
        messaging=messaging,
        stt=stt,
        llm=llm,
        upload_fn=upload_fn,
    )
    return JSONResponse(status_code=200, content={"status": "accepted", "queued": 1, "deduped": 0})
