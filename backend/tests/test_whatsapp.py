"""Tests for Phase 5 WhatsApp webhook, dedupe, media handling, rollover, and providers."""

from datetime import timedelta
import base64
import hashlib
import hmac
import json
import re
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from api import whatsapp
from app.db import Base, get_db
from app.main import app
from app.models import Complaint, Conversation, Evidence, Farmer, Message, utcnow
from engine.state import ConversationStage
from providers.base import LLMProvider, LLMResponse, STTProvider, ToolCall
from providers.factory import get_messaging_provider
from providers.messaging_meta import MetaWhatsAppProvider
from providers.messaging_twilio import TwilioWhatsAppProvider
from providers.mock_providers import MockMessagingProvider, MockSTTProvider


class ScriptedWhatsAppLLM(LLMProvider):
    def __init__(self, turns: list[LLMResponse]):
        self._turns = list(turns)

    def chat(self, messages, tools=None, system=None) -> LLMResponse:
        if not self._turns:
            return LLMResponse(text="कृपया माहिती द्या.", tool_calls=[])
        return self._turns.pop(0)


class LowConfidenceSTT(STTProvider):
    def transcribe(self, audio_bytes: bytes, mime: str = "audio/wav", lang_hint: str | None = None) -> dict[str, Any]:
        return {"text": "???", "lang": lang_hint or "mr", "confidence": 0.2}


class StubMessaging(MockMessagingProvider):
    def __init__(self, media_map: dict[str, tuple[bytes, str]] | None = None) -> None:
        super().__init__()
        self._media_map = media_map or {}

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        if media_id in self._media_map:
            return self._media_map[media_id]
        return super().download_media(media_id)


def _meta_payload(phone: str, msg_id: str, msg_type: str = "text", **kwargs) -> dict[str, Any]:
    msg: dict[str, Any] = {"from": phone, "id": msg_id, "timestamp": "1700000000", "type": msg_type}
    if msg_type == "text":
        msg["text"] = {"body": kwargs.get("body", "hello")}
    elif msg_type == "audio":
        msg["audio"] = {"id": kwargs.get("media_id", "aud-1")}
    elif msg_type == "image":
        img = {"id": kwargs.get("media_id", "img-1")}
        if "caption" in kwargs:
            img["caption"] = kwargs["caption"]
        msg["image"] = img
    elif msg_type == "document":
        doc = {"id": kwargs.get("media_id", "doc-1"), "filename": kwargs.get("filename", "bill.pdf")}
        if "caption" in kwargs:
            doc["caption"] = kwargs["caption"]
        msg["document"] = doc

    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "e1", "changes": [{"field": "messages", "value": {"messages": [msg]}}]}],
    }


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


@pytest.fixture()
def wa_env(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "")
    engine = create_engine(
        f"sqlite:///{tmp_path / 'wa_test.db'}",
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

    stored_objects: dict[str, tuple[bytes, str]] = {}
    messaging = StubMessaging(
        media_map={
            "aud-1": (b"fake-ogg-bytes", "audio/ogg"),
            "img-1": (b"fake-jpeg-bytes", "image/jpeg"),
            "doc-1": (b"%PDF-1.4 fake pdf", "application/pdf"),
        }
    )
    stt = MockSTTProvider()
    llm_holder = {"llm": ScriptedWhatsAppLLM([])}

    def override_get_db():
        with SessionFactory() as session:
            yield session

    def override_upload(key: str, data: bytes, mime: str) -> str:
        stored_objects[key] = (data, mime)
        return key

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[whatsapp.get_session_factory] = lambda: SessionFactory
    app.dependency_overrides[whatsapp.get_messaging_dep] = lambda: messaging
    app.dependency_overrides[whatsapp.get_stt_dep] = lambda: stt
    app.dependency_overrides[whatsapp.get_llm_dep] = lambda: llm_holder["llm"]
    app.dependency_overrides[whatsapp.get_storage_upload_dep] = lambda: override_upload

    client = TestClient(app)
    yield {
        "client": client,
        "SessionFactory": SessionFactory,
        "messaging": messaging,
        "stored_objects": stored_objects,
        "llm_holder": llm_holder,
    }
    app.dependency_overrides.clear()
    engine.dispose()


def test_webhook_verification_and_signature_failure(wa_env, monkeypatch) -> None:
    client: TestClient = wa_env["client"]
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "my-verify-token")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "top-secret")

    ok = client.get(
        "/webhooks/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "my-verify-token", "hub.challenge": "12345"},
    )
    assert ok.status_code == 200
    assert ok.text == "12345"

    bad_verify = client.get(
        "/webhooks/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "12345"},
    )
    assert bad_verify.status_code == 403

    raw = json.dumps(_meta_payload("919876543210", "wamid.sig1")).encode("utf-8")
    missing_sig = client.post("/webhooks/whatsapp", content=raw, headers={"Content-Type": "application/json"})
    assert missing_sig.status_code == 403

    bad_sig = client.post(
        "/webhooks/whatsapp",
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert bad_sig.status_code == 403

    good_sig = client.post(
        "/webhooks/whatsapp",
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": _sign(raw, "top-secret")},
    )
    assert good_sig.status_code == 200
    assert good_sig.json()["queued"] == 1


def test_duplicate_webhook_deliveries_do_not_double_reply(wa_env, monkeypatch) -> None:
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "")
    client: TestClient = wa_env["client"]
    messaging: StubMessaging = wa_env["messaging"]
    wa_env["llm_holder"]["llm"] = ScriptedWhatsAppLLM(
        [LLMResponse(text="कृपया तुमचे नाव सांगा.", tool_calls=[])]
    )

    payload = _meta_payload("919876543211", "wamid.dup-1", body="मला मदत हवी आहे")
    r1 = client.post("/webhooks/whatsapp", json=payload)
    r2 = client.post("/webhooks/whatsapp", json=payload)

    assert r1.status_code == 200
    assert r1.json() == {"status": "accepted", "queued": 1, "deduped": 0}
    assert r2.status_code == 200
    assert r2.json() == {"status": "accepted", "queued": 0, "deduped": 1}
    assert len(messaging.sent_messages) == 1


def test_whatsapp_end_to_end_ends_with_complaint_code(wa_env, monkeypatch) -> None:
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "")
    client: TestClient = wa_env["client"]
    messaging: StubMessaging = wa_env["messaging"]
    SessionFactory = wa_env["SessionFactory"]

    wa_env["llm_holder"]["llm"] = ScriptedWhatsAppLLM(
        [
            LLMResponse(
                text="तुमच्या पिकाचे नुकसान झाल्याचे समजले, कृपया गाव व पिकाची माहिती द्या.",
                tool_calls=[
                    ToolCall("1", "classify_category", {"category": "CROP_INSURANCE", "confidence": 0.95, "urgency_hint": "HIGH"}),
                    ToolCall(
                        "2",
                        "update_slots",
                        {
                            "slots": {
                                "farmer_name": "Sunil More",
                                "district": "Solapur",
                                "taluka": "Barshi",
                                "village": "Vairag",
                                "problem_description": "Crop loss claim pending",
                                "crop": "soybean",
                                "season": "kharif",
                                "loss_date": "2026-10-10",
                            }
                        },
                    ),
                ],
            ),
            # Turn 2: response to optional evidence ask -> transitions to CONFIRM read-back
            LLMResponse(text="", tool_calls=[]),
            # Turn 3: yes confirmation -> registers complaint
            LLMResponse(
                text="",
                tool_calls=[ToolCall("3", "confirm_and_register", {"confirmed": True})],
            ),
        ]
    )

    phone = "919876543212"
    client.post("/webhooks/whatsapp", json=_meta_payload(phone, "wamid.e2e-1", body="माझ्या सोयाबीन विम्याचा हप्ता मिळाला नाही"))
    client.post("/webhooks/whatsapp", json=_meta_payload(phone, "wamid.e2e-2", body="नाही फोटो नाही"))
    client.post("/webhooks/whatsapp", json=_meta_payload(phone, "wamid.e2e-3", body="हो"))

    assert len(messaging.sent_messages) == 3
    final_reply = messaging.sent_messages[-1]["text"]
    assert re.search(r"KS-\d{4}-\d{6}", final_reply)

    with SessionFactory() as db:
        assert db.query(Complaint).count() == 1


def test_whatsapp_voice_note_and_low_confidence_stt(wa_env, monkeypatch) -> None:
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "")
    client: TestClient = wa_env["client"]
    messaging: StubMessaging = wa_env["messaging"]
    SessionFactory = wa_env["SessionFactory"]

    wa_env["llm_holder"]["llm"] = ScriptedWhatsAppLLM(
        [
            LLMResponse(
                text="तुमचे पीक नुकसानीचे नाव सांगा.",
                tool_calls=[ToolCall("1", "classify_category", {"category": "CROP_DAMAGE_DISEASE", "confidence": 0.9, "urgency_hint": "MEDIUM"})],
            )
        ]
    )

    r1 = client.post("/webhooks/whatsapp", json=_meta_payload("919876543213", "wamid.aud-1", msg_type="audio", media_id="aud-1"))
    assert r1.status_code == 200
    assert len(messaging.sent_messages) == 1

    with SessionFactory() as db:
        farmer_msg = db.query(Message).filter_by(media_id="aud-1").first()
        assert farmer_msg is not None
        assert farmer_msg.stt_confidence == pytest.approx(0.95)

    # Low-confidence STT should ask to repeat directly without touching LLM
    app.dependency_overrides[whatsapp.get_stt_dep] = lambda: LowConfidenceSTT()
    r2 = client.post("/webhooks/whatsapp", json=_meta_payload("919876543213", "wamid.aud-2", msg_type="audio", media_id="aud-1"))
    assert r2.status_code == 200
    assert len(messaging.sent_messages) == 2
    assert "स्पष्ट" in messaging.sent_messages[-1]["text"] or "repeat" in messaging.sent_messages[-1]["text"].lower()


def test_whatsapp_image_first_and_pdf_upload_attached(wa_env, monkeypatch) -> None:
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "")
    client: TestClient = wa_env["client"]
    messaging: StubMessaging = wa_env["messaging"]
    stored_objects = wa_env["stored_objects"]
    SessionFactory = wa_env["SessionFactory"]

    phone = "919876543214"
    # Image sent first with no caption -> asks what it shows
    client.post("/webhooks/whatsapp", json=_meta_payload(phone, "wamid.img-1", msg_type="image", media_id="img-1"))
    assert len(messaging.sent_messages) == 1
    assert any(k.startswith("evidence/conv_") for k in stored_objects)

    # PDF uploaded with caption -> creates Evidence(kind="pdf")
    wa_env["llm_holder"]["llm"] = ScriptedWhatsAppLLM(
        [
            LLMResponse(
                text="तुमचे पूर्ण नाव काय आहे?",
                tool_calls=[ToolCall("1", "classify_category", {"category": "SEED_FERTILIZER", "confidence": 0.9, "urgency_hint": "MEDIUM"})],
            )
        ]
    )
    client.post(
        "/webhooks/whatsapp",
        json=_meta_payload(phone, "wamid.pdf-1", msg_type="document", media_id="doc-1", filename="seed_bill.pdf", caption="हे माझे बियाण्याचे बिल आहे"),
    )
    with SessionFactory() as db:
        ev_rows = db.query(Evidence).all()
        assert {e.kind for e in ev_rows} == {"photo", "pdf"}


def test_conversation_rollover_after_registered_and_24h_idle(wa_env, monkeypatch) -> None:
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "")
    client: TestClient = wa_env["client"]
    SessionFactory = wa_env["SessionFactory"]

    with SessionFactory() as db:
        farmer = Farmer(phone="+919876543215", preferred_lang="en")
        db.add(farmer)
        db.flush()
        old_convo = Conversation(
            farmer_id=farmer.id,
            channel="whatsapp",
            lang="en",
            stage=ConversationStage.UNDERSTAND.value,
            started_at=utcnow() - timedelta(hours=25),
        )
        db.add(old_convo)
        db.flush()
        db.add(
            Message(
                conversation_id=old_convo.id,
                role="farmer",
                content="old msg",
                created_at=utcnow() - timedelta(hours=25),
            )
        )
        db.commit()
        old_id = old_convo.id

    wa_env["llm_holder"]["llm"] = ScriptedWhatsAppLLM(
        [LLMResponse(text="Hello! How can I help?", tool_calls=[])]
    )
    client.post("/webhooks/whatsapp", json=_meta_payload("919876543215", "wamid.roll-1", body="New issue today"))

    with SessionFactory() as db:
        convos = db.query(Conversation).order_by(Conversation.id.asc()).all()
        assert len(convos) == 2
        assert convos[0].id == old_id
        assert convos[0].ended_at is not None
        assert convos[1].stage == ConversationStage.UNDERSTAND.value

        # Mark second conversation REGISTERED and verify next message creates a 3rd conversation
        convos[1].stage = ConversationStage.REGISTERED.value
        db.commit()

    wa_env["llm_holder"]["llm"] = ScriptedWhatsAppLLM(
        [LLMResponse(text="Sure, tell me your new problem.", tool_calls=[])]
    )
    client.post("/webhooks/whatsapp", json=_meta_payload("919876543215", "wamid.roll-2", body="Another complaint"))

    with SessionFactory() as db:
        assert db.query(Conversation).count() == 3


def test_mask_phone_split_and_real_provider_clients(monkeypatch) -> None:
    assert whatsapp.mask_phone("+919876543210") == "+91******3210"
    assert len(whatsapp.split_message("word " * 1000, max_len=100)) > 1

    # MetaWhatsAppProvider with MockTransport
    def meta_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"messages": [{"id": "wamid.out"}]})
        if request.url.path.endswith("/media-1"):
            return httpx.Response(200, json={"url": "https://cdn.example/dl", "mime_type": "audio/ogg"})
        return httpx.Response(200, content=b"ogg-bytes")

    meta = MetaWhatsAppProvider(
        access_token="tok",
        phone_number_id="pnid",
        http_client=httpx.Client(transport=httpx.MockTransport(meta_handler)),
    )
    assert meta.send_text("+919876543210", "hi")["messages"][0]["id"] == "wamid.out"
    assert meta.download_media("media-1") == (b"ogg-bytes", "audio/ogg")

    # TwilioWhatsAppProvider with MockTransport
    def twilio_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"sid": "SM123"})

    tw = TwilioWhatsAppProvider(
        account_sid="AC1",
        auth_token="tok",
        from_number="+14155238886",
        http_client=httpx.Client(transport=httpx.MockTransport(twilio_handler)),
    )
    assert tw.send_text("+919876543210", "hi")["sid"] == "SM123"

    monkeypatch.setenv("MESSAGING_PROVIDER", "meta")
    assert isinstance(get_messaging_provider(), MetaWhatsAppProvider)
    monkeypatch.setenv("MESSAGING_PROVIDER", "twilio")
    assert isinstance(get_messaging_provider(), TwilioWhatsAppProvider)


def test_twilio_whatsapp_number_fallback_and_webhook_signature(wa_env, monkeypatch) -> None:
    # Separate WhatsApp sandbox number takes precedence over Voice TWILIO_PHONE_NUMBER
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC_TEST")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tw_secret")
    monkeypatch.setenv("TWILIO_PHONE_NUMBER", "+14150001111")
    monkeypatch.setenv("TWILIO_WHATSAPP_NUMBER", "+14155238886")

    tw_wa = TwilioWhatsAppProvider()
    assert tw_wa.from_number == "+14155238886"
    assert TwilioWhatsAppProvider(from_number="+1 737 250 8034")._sender() == "whatsapp:+17372508034"

    # Falls back to TWILIO_PHONE_NUMBER if TWILIO_WHATSAPP_NUMBER is unset
    monkeypatch.setenv("TWILIO_WHATSAPP_NUMBER", "")
    tw_fallback = TwilioWhatsAppProvider()
    assert tw_fallback.from_number == "+14150001111"

    # Webhook enforces X-Twilio-Signature when TWILIO_AUTH_TOKEN is set
    client: TestClient = wa_env["client"]
    messaging: StubMessaging = wa_env["messaging"]
    wa_env["llm_holder"]["llm"] = ScriptedWhatsAppLLM(
        [LLMResponse(text="तुमचे नाव सांगा.", tool_calls=[])]
    )

    form_data = {
        "MessageSid": "SM_TW_1",
        "From": "whatsapp:+919876543299",
        "Body": "माझ्या पिकाचे नुकसान झाले",
        "NumMedia": "0",
    }
    bad = client.post(
        "/webhooks/whatsapp/twilio",
        data=form_data,
        headers={"Host": "demo.trycloudflare.com", "X-Forwarded-Proto": "https"},
    )
    assert bad.status_code == 403

    url = "https://demo.trycloudflare.com/webhooks/whatsapp/twilio"
    sig_input = url + "".join(f"{k}{v}" for k, v in sorted(form_data.items()))
    valid_sig = base64.b64encode(
        hmac.new(b"tw_secret", sig_input.encode("utf-8"), hashlib.sha1).digest()
    ).decode("ascii")

    ok = client.post(
        "/webhooks/whatsapp/twilio",
        data=form_data,
        headers={
            "Host": "demo.trycloudflare.com",
            "X-Forwarded-Proto": "https",
            "X-Twilio-Signature": valid_sig,
        },
    )
    assert ok.status_code == 200
    assert ok.json()["queued"] == 1
    assert len(messaging.sent_messages) == 1
