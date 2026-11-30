"""Tests for Phase 8 admin JWT auth, complaint filtering, detail view, and status update rules."""

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from api import admin as admin_api
from app.db import Base, get_db
from app.main import app
from app.models import Conversation, Evidence, Farmer, Message, UrgencyLevel
from services.complaints import create_complaint


@pytest.fixture()
def admin_env(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_BOOTSTRAP_EMAIL", "admin@kisansaathi.local")
    monkeypatch.setenv("ADMIN_BOOTSTRAP_PASSWORD", "StrongPass123!")
    monkeypatch.setenv("SECRET_KEY", "test-jwt-secret-key-for-phase8")

    engine = create_engine(
        f"sqlite:///{tmp_path / 'phase8_admin.db'}",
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
    app.dependency_overrides[admin_api.get_signed_url_dep] = (
        lambda: lambda key, exp=3600: f"https://minio.local/signed/{key}?exp={exp}"
    )

    client = TestClient(app)
    yield {"client": client, "SessionFactory": SessionFactory}
    app.dependency_overrides.clear()
    engine.dispose()


def _seed_sample_data(SessionFactory) -> tuple[str, str]:
    with SessionFactory() as db:
        f1 = Farmer(
            phone="+919811112222",
            name="Ramesh Pawar",
            preferred_lang="mr",
            village="Khed",
            taluka="Khed",
            district="Pune",
        )
        f2 = Farmer(
            phone="+919833334444",
            name="Seema Kulkarni",
            preferred_lang="hi",
            village="Paithan",
            taluka="Paithan",
            district="Aurangabad",
        )
        db.add_all([f1, f2])
        db.flush()

        c1_convo = Conversation(farmer_id=f1.id, channel="whatsapp", lang="mr", stage="REGISTERED")
        db.add(c1_convo)
        db.flush()
        db.add(Message(conversation_id=c1_convo.id, role="farmer", content="माझे सोयाबीन नुकसान झाले"))
        db.add(Message(conversation_id=c1_convo.id, role="assistant", content="तक्रार नोंदवली आहे."))

        c1 = create_complaint(
            db,
            farmer=f1,
            conversation=c1_convo,
            category="CROP_INSURANCE",
            slots={"crop": "soybean", "season": "kharif"},
            description="Soybean crop damaged by hailstorm",
            urgency=UrgencyLevel.HIGH,
            formal_text="Formal text draft",
            commit=False,
        )
        c2 = create_complaint(
            db,
            farmer=f2,
            conversation=None,
            category="PM_KISAN",
            slots={"pending_installment": "18"},
            description="PM Kisan 18th installment pending",
            urgency=UrgencyLevel.LOW,
            formal_text="PM Kisan formal text",
            commit=False,
        )
        db.flush()
        db.add(
            Evidence(
                complaint_id=c1.id,
                conversation_id=c1_convo.id,
                kind="photo",
                storage_key="evidence/conv_1/hail.jpg",
                mime="image/jpeg",
            )
        )
        db.commit()
        return c1.code, c2.code


def test_admin_login_and_auth_protection(admin_env) -> None:
    client: TestClient = admin_env["client"]

    unauth = client.get("/api/admin/complaints")
    assert unauth.status_code == 401

    bad = client.post(
        "/api/admin/login",
        json={"email": "admin@kisansaathi.local", "password": "wrong-password"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/api/admin/login",
        json={"email": "admin@kisansaathi.local", "password": "StrongPass123!"},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "admin@kisansaathi.local"
    assert data["access_token"]


def test_admin_list_filters_detail_and_status_update_rules(admin_env) -> None:
    client: TestClient = admin_env["client"]
    code_high, code_low = _seed_sample_data(admin_env["SessionFactory"])

    login = client.post(
        "/api/admin/login",
        json={"email": "admin@kisansaathi.local", "password": "StrongPass123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # List all -> HIGH urgency appears before LOW
    all_resp = client.get("/api/admin/complaints", headers=headers)
    assert all_resp.status_code == 200
    items = all_resp.json()["items"]
    assert all_resp.json()["total"] == 2
    assert [i["code"] for i in items] == [code_high, code_low]

    # Filter by category & search by village
    filtered = client.get(
        "/api/admin/complaints",
        params={"category": "PM_KISAN", "search": "Paithan"},
        headers=headers,
    )
    assert filtered.status_code == 200
    assert [i["code"] for i in filtered.json()["items"]] == [code_low]

    # Detail view includes signed evidence URLs, timeline, and conversation transcript
    detail_resp = client.get(f"/api/admin/complaints/{code_high}", headers=headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["farmer"]["village"] == "Khed"
    assert detail["formal_text"] == "Formal text draft"
    assert len(detail["evidence"]) == 1
    assert detail["evidence"][0]["signed_url"].startswith("https://minio.local/signed/")
    assert len(detail["conversation_transcript"]) == 2
    assert len(detail["status_events"]) == 1

    # Advance to READY_FOR_SUBMISSION
    r_ready = client.post(
        f"/api/admin/complaints/{code_high}/status",
        headers=headers,
        json={"to_status": "READY_FOR_SUBMISSION", "note": "Verified docs"},
    )
    assert r_ready.status_code == 200
    assert r_ready.json()["status"] == "READY_FOR_SUBMISSION"

    # Official status blocked without official_ref
    no_ref = client.post(
        f"/api/admin/complaints/{code_high}/status",
        headers=headers,
        json={"to_status": "SUBMITTED_OFFICIAL", "note": "Attempt", "official_ref": "", "verified": True},
    )
    assert no_ref.status_code == 422

    # Official status blocked without verified=True
    not_verified = client.post(
        f"/api/admin/complaints/{code_high}/status",
        headers=headers,
        json={"to_status": "SUBMITTED_OFFICIAL", "note": "Attempt", "official_ref": "PMFBY-88", "verified": False},
    )
    assert not_verified.status_code == 422

    # Official status succeeds with official_ref and verified=True
    ok_official = client.post(
        f"/api/admin/complaints/{code_high}/status",
        headers=headers,
        json={
            "to_status": "SUBMITTED_OFFICIAL",
            "note": "Submitted via PMFBY portal",
            "official_ref": "PMFBY-2026-8801",
            "verified": True,
        },
    )
    assert ok_official.status_code == 200
    ev = ok_official.json()["event"]
    assert ev["to_status"] == "SUBMITTED_OFFICIAL"
    assert ev["actor"].startswith("admin:")
    assert ev["official_ref"] == "PMFBY-2026-8801"
    assert ev["verified"] is True
