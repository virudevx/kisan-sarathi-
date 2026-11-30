"""Tests for live LLM adapters, RuleBasedLLMProvider, local signed storage, TwiML, and webchat."""

import json
import re
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from api import webcall
from app.db import Base, get_db
from app.main import app
from app.models import Complaint
from app.security import phone_rate_limiter
from app.storage import check_storage_health, generate_signed_url, upload_bytes
from providers.factory import get_llm_provider
from providers.llm_api import AnthropicLLMProvider, OpenAICompatibleLLMProvider
from providers.llm_rule import RuleBasedLLMProvider


@pytest.fixture()
def portal_env(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "local_ev"))
    monkeypatch.setenv("SECRET_KEY", "unit-test-secret-key-at-least-32-bytes-long")
    monkeypatch.setenv("PUBLIC_CALL_NUMBER", "+14155550100")
    monkeypatch.setenv("PUBLIC_WHATSAPP_NUMBER", "+14155238886")
    monkeypatch.setenv("PUBLIC_BASE_URL", "")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "")
    monkeypatch.setenv("MESSAGING_PROVIDER", "mock")
    phone_rate_limiter.reset()

    engine = create_engine(
        f"sqlite:///{tmp_path / 'portal.db'}",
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

    def override_get_db():
        with SessionFactory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[webcall.get_webcall_llm_dep] = lambda: RuleBasedLLMProvider()

    client = TestClient(app)
    yield {"client": client, "SessionFactory": SessionFactory}
    app.dependency_overrides.clear()
    engine.dispose()


def test_anthropic_and_openai_llm_providers_parse_tool_calls(monkeypatch) -> None:
    def anthropic_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "content": [
                    {"type": "text", "text": "Which district are you from?"},
                    {
                        "type": "tool_use",
                        "id": "toolu_1",
                        "name": "classify_category",
                        "input": {"category": "PM_KISAN", "confidence": 0.95, "urgency_hint": "LOW"},
                    },
                ]
            },
        )

    anth = AnthropicLLMProvider(
        api_key="test-anth-key",
        http_client=httpx.Client(transport=httpx.MockTransport(anthropic_handler)),
    )
    a_resp = anth.chat(
        [{"role": "user", "content": "PM Kisan installment missing"}],
        tools=[{"name": "classify_category", "description": "Classify", "parameters": {"type": "object"}}],
        system="System",
    )
    assert "district" in a_resp.text
    assert a_resp.tool_calls[0].name == "classify_category"
    assert a_resp.tool_calls[0].arguments["category"] == "PM_KISAN"

    def openai_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Which crop was insured?",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "classify_category",
                                        "arguments": json.dumps(
                                            {"category": "CROP_INSURANCE", "confidence": 0.91, "urgency_hint": "HIGH"}
                                        ),
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
        )

    oai = OpenAICompatibleLLMProvider(
        api_key="test-oai-key",
        http_client=httpx.Client(transport=httpx.MockTransport(openai_handler)),
    )
    o_resp = oai.chat(
        [{"role": "user", "content": "Insurance claim stuck"}],
        tools=[{"name": "classify_category", "description": "Classify", "parameters": {"type": "object"}}],
    )
    assert "crop" in o_resp.text
    assert o_resp.tool_calls[0].arguments["category"] == "CROP_INSURANCE"

    for name, cls in [
        ("rule", RuleBasedLLMProvider),
        ("anthropic", AnthropicLLMProvider),
        ("openai", OpenAICompatibleLLMProvider),
        ("groq", OpenAICompatibleLLMProvider),
    ]:
        monkeypatch.setenv("LLM_PROVIDER", name)
        assert isinstance(get_llm_provider(), cls)


def test_local_storage_health_and_hmac_signed_urls(portal_env) -> None:
    client: TestClient = portal_env["client"]
    assert check_storage_health() == "ok"

    key = upload_bytes("evidence/test/receipt.png", b"PNGDATA", "image/png")
    signed_url = generate_signed_url(key, expires_in=300)
    assert signed_url.startswith("/api/evidence/local?")

    ok = client.get(signed_url)
    assert ok.status_code == 200
    assert ok.content == b"PNGDATA"

    parsed = urlparse(signed_url)
    qs = parse_qs(parsed.query)
    tampered = client.get(f"/api/evidence/local?key={qs['key'][0]}&exp={qs['exp'][0]}&sig=badhex")
    assert tampered.status_code == 403


def test_public_config_twiml_and_end_to_end_webchat_rule_llm(portal_env) -> None:
    client: TestClient = portal_env["client"]
    SessionFactory = portal_env["SessionFactory"]

    cfg = client.get("/api/public/config")
    assert cfg.status_code == 200
    cfg_data = cfg.json()
    assert cfg_data["tel_url"] == "tel:+14155550100"
    assert cfg_data["whatsapp_url"].startswith("https://wa.me/14155238886")

    twiml_resp = client.post(
        "/webhooks/voice/twiml?lang=mr",
        data={"From": "+919876543210"},
        headers={"Host": "demo.trycloudflare.com", "X-Forwarded-Proto": "https"},
    )
    assert twiml_resp.status_code == 200
    assert "application/xml" in twiml_resp.headers["content-type"]
    assert "wss://demo.trycloudflare.com/ws/voice" in twiml_resp.text
    assert "<Connect>" in twiml_resp.text

    # Complete a full multi-turn PM_KISAN complaint via POST /api/webchat/turn using RuleBasedLLMProvider
    phone = "+919877665544"
    turns = [
        "My PM Kisan installment is pending",  # classify -> asks farmer_name
        "Suresh Patil",                         # -> district
        "Pune",                                 # -> taluka
        "Haveli",                               # -> village
        "Wagholi",                              # -> problem_description
        "18th installment not credited",        # -> registered
        "yes",                                  # -> pending_installment
        "18",                                   # -> EVIDENCE
        "no photo",                             # -> CONFIRM read-back
        "yes",                                  # -> REGISTERED
    ]
    cid = None
    last_data = None
    for msg in turns:
        payload = {"phone": phone, "text": msg, "lang_hint": "en"}
        if cid is not None:
            payload["conversation_id"] = cid
        r = client.post("/api/webchat/turn", json=payload)
        assert r.status_code == 200
        last_data = r.json()
        cid = last_data["conversation_id"]

    assert last_data is not None
    assert last_data["stage"] == "REGISTERED"
    assert re.search(r"KS-\d{4}-\d{6}", last_data["reply_text"])
    assert "not yet submitted to the government" in last_data["reply_text"]

    with SessionFactory() as db:
        assert db.query(Complaint).count() == 1


def test_public_config_webcall_and_whatsapp_sandbox_join(portal_env, monkeypatch) -> None:
    client: TestClient = portal_env["client"]
    monkeypatch.setenv("PUBLIC_CALL_NUMBER", "")
    monkeypatch.setenv("TWILIO_PHONE_NUMBER", "")
    monkeypatch.setenv("PUBLIC_WHATSAPP_NUMBER", "")
    monkeypatch.setenv("TWILIO_WHATSAPP_NUMBER", "+14155238886")
    monkeypatch.setenv("TWILIO_WHATSAPP_SANDBOX_JOIN", "join bright-tiger")

    cfg = client.get("/api/public/config")
    assert cfg.status_code == 200
    data = cfg.json()
    assert data["call_number"] is None
    assert data["tel_url"] is None
    assert data["whatsapp_number"] == "+14155238886"
    assert data["whatsapp_url"].startswith("https://wa.me/14155238886")
    assert data["whatsapp_sandbox_join"] == "join bright-tiger"
    assert data["whatsapp_sandbox_join_url"] == "https://wa.me/14155238886?text=join%20bright-tiger"


def test_rule_llm_classifies_natural_issue_sentences(portal_env) -> None:
    client: TestClient = portal_env["client"]
    cases = [
        ("+919800001101", "My soybean crop was damaged due to heavy rain.", "What is your full name?"),
        ("+919800001102", "My PMFBY crop insurance claim was rejected.", "What is your full name?"),
        ("+919800001103", "Fake seeds did not germinate at all.", "What is your full name?"),
        ("+919800001104", "There is no water in our village canal.", "What is your full name?"),
        ("+919800001105", "My PM Kisan 2000 installment is stuck.", "What is your full name?"),
    ]
    for phone, text, expected_followup in cases:
        resp = client.post(
            "/api/webchat/turn",
            json={"phone": phone, "text": text, "lang_hint": "en"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["stage"] == "CATEGORY_FOLLOWUPS"
        assert expected_followup in body["reply_text"]
        assert any(a.get("tool") == "classify_category" for a in body["actions"])


class _StubWebMessaging:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send_text(self, to: str, text: str) -> dict:
        self.sent.append((to, text))
        return {"id": f"wa-{len(self.sent)}"}


def test_webchat_photo_upload_links_evidence_and_notifies_whatsapp(portal_env) -> None:
    client: TestClient = portal_env["client"]
    SessionFactory = portal_env["SessionFactory"]
    stub_wa = _StubWebMessaging()
    stored: dict[str, bytes] = {}
    app.dependency_overrides[webcall.get_webcall_messaging_dep] = lambda: stub_wa
    app.dependency_overrides[webcall.get_webcall_storage_dep] = lambda: (
        lambda key, data, _mime: stored.__setitem__(key, data) or key
    )

    phone = "+91 9822001122"
    r1 = client.post(
        "/api/webchat/turn",
        json={"phone": phone, "text": "Fake seeds did not germinate", "lang_hint": "en"},
    )
    assert r1.status_code == 200
    cid = r1.json()["conversation_id"]

    up = client.post(
        "/api/webchat/evidence",
        data={"phone": phone, "conversation_id": str(cid), "lang_hint": "en"},
        files={"file": ("packet.png", b"\x89PNG\r\n\x1a\nMOCKPNG", "image/png")},
    )
    assert up.status_code == 200
    up_data = up.json()
    assert up_data["evidence_kind"] == "photo"
    assert len(stored) == 1


def test_direct_complaint_registration_with_evidence_and_whatsapp(portal_env) -> None:
    client: TestClient = portal_env["client"]
    SessionFactory = portal_env["SessionFactory"]
    stub_wa = _StubWebMessaging()
    stored: dict[str, bytes] = {}
    app.dependency_overrides[webcall.get_webcall_messaging_dep] = lambda: stub_wa
    app.dependency_overrides[webcall.get_webcall_storage_dep] = lambda: (
        lambda key, data, _mime: stored.__setitem__(key, data) or key
    )

    resp = client.post(
        "/api/complaints/direct",
        data={
            "phone": "+91 9811223344",
            "farmer_name": "Virendra Patil",
            "village": "Baramati",
            "taluka": "Baramati",
            "district": "Pune",
            "category": "CROP_DAMAGE_DISEASE",
            "urgency": "HIGH",
            "description": "Soybean crop damaged by unseasonal rain",
            "extra_detail": "Soybean, 2 acres",
            "lang": "en",
            "send_whatsapp": "true",
        },
        files=[("files", ("crop.jpg", b"\xff\xd8\xff\xe0MOCKJPG", "image/jpeg"))],
    )
    assert resp.status_code == 200
    data = resp.json()
    assert re.match(r"KS-\d{4}-\d{6}", data["complaint_code"])
    assert data["status"] == "REGISTERED_INTERNAL"
    assert "not yet submitted to the government" in data["disclaimer"]
    assert data["evidence_count"] == 1
    assert data["whatsapp_notified"] is True
    assert len(stub_wa.sent) == 1
    assert stub_wa.sent[0][0] == "+919811223344"
    assert data["complaint_code"] in stub_wa.sent[0][1]

    with SessionFactory() as db:
        comp = db.query(Complaint).filter_by(code=data["complaint_code"]).one()
        assert comp.formal_text and "Virendra Patil" in comp.formal_text
        assert comp.farmer.phone == "+919811223344"
