"""Tests for Phase 7 complaint finalisation, formal text generation, disclaimer, and public lookup API."""

import json
import re

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.main import app
from app.models import ComplaintStatus, Conversation, Farmer
from engine.conversation import handle_turn
from engine.state import ConversationStage
from providers.base import LLMProvider, LLMResponse, ToolCall
from services.complaints import get_by_code
from services.docs import build_structured_complaint, generate_summary_and_formal_text
from services.status import transition


class FakeDocLLM(LLMProvider):
    """Fake LLM that formats formal text strictly from the JSON payload passed to it."""

    def chat(self, messages, tools=None, system=None) -> LLMResponse:
        content = messages[-1]["content"]
        json_part = content.split("Structured complaint JSON:\n", 1)[1]
        data = json.loads(json_part)
        farmer_name = data["farmer"]["name"]
        village = data["location"]["village"]
        district = data["location"]["district"]
        crop = data["slots"].get("crop", "")
        loss_date = data["dates"].get("loss_date", "")
        code = data["code"]
        text = (
            f"Formal Grievance {code}\n"
            f"Applicant: {farmer_name}, Village: {village}, District: {district}\n"
            f"Crop: {crop}, Loss Date: {loss_date}\n"
            f"Description: {data['description']}\n"
            "Disclaimer: Registered with Kisan Saathi, not yet submitted to the government."
        )
        return LLMResponse(text=text, tool_calls=[], raw={"fake_doc": True})


class ConfirmLLM(LLMProvider):
    def chat(self, messages, tools=None, system=None) -> LLMResponse:
        return LLMResponse(
            text="",
            tool_calls=[ToolCall("c1", "confirm_and_register", {"confirmed": True})],
        )


@pytest.fixture()
def phase7_env(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'phase7.db'}",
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
    client = TestClient(app)
    yield {"client": client, "SessionFactory": SessionFactory}
    app.dependency_overrides.clear()
    engine.dispose()


def test_formal_text_snapshot_contains_only_slot_facts_and_disclaimer(phase7_env) -> None:
    SessionFactory = phase7_env["SessionFactory"]
    with SessionFactory() as db:
        farmer = Farmer(phone="+919877001122", preferred_lang="mr")
        db.add(farmer)
        db.flush()
        convo = Conversation(
            farmer_id=farmer.id,
            channel="whatsapp",
            lang="mr",
            stage=ConversationStage.CONFIRM.value,
            category="CROP_INSURANCE",
            slots={
                "farmer_name": "Prakash Jadhav",
                "district": "Osmanabad",
                "taluka": "Tuljapur",
                "village": "Naldurg",
                "problem_description": "Hailstorm damaged soybean",
                "crop": "soybean",
                "season": "kharif",
                "loss_date": "2026-10-18",
                "application_or_claim_number": "PMFBY-998877",
            },
        )
        db.add(convo)
        db.commit()
        convo_id = convo.id

        res = handle_turn(
            convo_id,
            "हो, नोंदवा",
            db=db,
            llm=ConfirmLLM(),
            doc_llm=FakeDocLLM(),
        )
        assert res["stage"] == ConversationStage.REGISTERED.value
        assert "शासनाकडे सादर केलेली नाही" in res["reply_text"]
        assert "14447" in res["reply_text"]

        reg_action = next(a for a in res["actions"] if a["tool"] == "confirm_and_register")
        code = reg_action["complaint_code"]
        complaint = get_by_code(db, code)
        assert complaint is not None
        assert complaint.summary is not None and code in complaint.summary
        assert complaint.formal_text is not None

        # Snapshot assertions: slot facts present, disclaimer present, no invented facts
        expected_snapshot = (
            f"Formal Grievance {code}\n"
            "Applicant: Prakash Jadhav, Village: Naldurg, District: Osmanabad\n"
            "Crop: soybean, Loss Date: 2026-10-18\n"
            "Description: Hailstorm damaged soybean\n"
            "Disclaimer: Registered with Kisan Saathi, not yet submitted to the government."
        )
        assert complaint.formal_text == expected_snapshot

        structured = build_structured_complaint(complaint)
        assert structured["dates"] == {"loss_date": "2026-10-18"}
        assert structured["reference_numbers"] == {"application_or_claim_number": "PMFBY-998877"}


@pytest.mark.parametrize("lang,confirm_word,expected_marker", [
    ("mr", "हो", "अद्याप शासनाकडे सादर केलेली नाही"),
    ("hi", "हाँ", "अभी सरकार के पास जमा नहीं"),
    ("en", "yes", "Registered with Kisan Saathi, not yet submitted to the government"),
])
def test_deterministic_formal_text_and_completion_disclaimer_in_all_languages(
    phase7_env,
    lang: str,
    confirm_word: str,
    expected_marker: str,
) -> None:
    SessionFactory = phase7_env["SessionFactory"]
    with SessionFactory() as db:
        farmer = Farmer(phone=f"+91987700{lang}", preferred_lang=lang)
        db.add(farmer)
        db.flush()
        convo = Conversation(
            farmer_id=farmer.id,
            channel="web",
            lang=lang,
            stage=ConversationStage.CONFIRM.value,
            category="PM_KISAN",
            slots={
                "farmer_name": "Anita Deshmukh",
                "district": "Wardha",
                "taluka": "Hinganghat",
                "village": "Wani",
                "problem_description": "18th installment pending",
                "registered": True,
                "pending_installment": "18",
            },
        )
        db.add(convo)
        db.commit()

        res = handle_turn(convo.id, confirm_word, db=db, llm=ConfirmLLM())
        assert expected_marker in res["reply_text"]
        assert re.search(r"KS-\d{4}-\d{6}", res["reply_text"])

        reg_action = next(a for a in res["actions"] if a["tool"] == "confirm_and_register")
        complaint = get_by_code(db, reg_action["complaint_code"])
        assert complaint is not None
        assert "not yet submitted to the government" in complaint.formal_text.lower()
        if lang != "en":
            assert "--- English Draft ---" in complaint.formal_text


def test_public_complaint_lookup_endpoint_privacy_and_official_status(phase7_env) -> None:
    client: TestClient = phase7_env["client"]
    SessionFactory = phase7_env["SessionFactory"]

    with SessionFactory() as db:
        farmer = Farmer(phone="+919811223344", preferred_lang="en")
        db.add(farmer)
        db.flush()
        convo = Conversation(
            farmer_id=farmer.id,
            channel="whatsapp",
            lang="en",
            stage=ConversationStage.CONFIRM.value,
            category="SEED_FERTILIZER",
            slots={
                "farmer_name": "Dnyaneshwar",
                "district": "Jalna",
                "taluka": "Ambad",
                "village": "Rohilagad",
                "problem_description": "Fake cotton seed",
                "product_name": "Bt Cotton",
                "seller_shop": "Kisan Kendra",
                "purchase_date": "2026-06-15",
            },
        )
        db.add(convo)
        db.commit()
        res = handle_turn(convo.id, "yes", db=db, llm=ConfirmLLM())
        code = next(a for a in res["actions"] if a["tool"] == "confirm_and_register")["complaint_code"]

    # Matching phone succeeds with farmer-safe fields and internal disclaimer
    ok = client.get(f"/api/complaints/{code}", params={"phone": "+919811223344"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["code"] == code
    assert body["status"] == "REGISTERED_INTERNAL"
    assert body["is_official_submission"] is False
    assert "not yet submitted to the government" in body["disclaimer"]
    assert "phone" not in body  # never leaks phone PII

    # Mismatched phone returns 404 (no cross-farmer leakage)
    wrong_phone = client.get(f"/api/complaints/{code}", params={"phone": "+919999999999"})
    assert wrong_phone.status_code == 404

    # Unknown code returns 404
    missing = client.get("/api/complaints/KS-2026-999999", params={"phone": "+919811223344"})
    assert missing.status_code == 404

    # Admin updates status to SUBMITTED_OFFICIAL with verified=True
    with SessionFactory() as db:
        c = get_by_code(db, code)
        transition(c, ComplaintStatus.READY_FOR_SUBMISSION, actor="system")
        transition(
            c,
            ComplaintStatus.SUBMITTED_OFFICIAL,
            actor="admin:1",
            note="Submitted on portal",
            official_ref="DAO-2026-771",
            verified=True,
        )

    after = client.get(f"/api/complaints/{code}", params={"phone": "+919811223344"})
    assert after.status_code == 200
    after_body = after.json()
    assert after_body["status"] == "SUBMITTED_OFFICIAL"
    assert after_body["is_official_submission"] is True
    assert after_body["official_ref"] == "DAO-2026-771"
