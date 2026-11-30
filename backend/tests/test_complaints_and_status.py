"""Tests for data model, complaint service, status machine, DB triggers, and concurrency."""

from concurrent.futures import ThreadPoolExecutor
import re

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db import Base
from app.models import (
    Complaint,
    ComplaintCategory,
    ComplaintStatus,
    Conversation,
    Farmer,
    StatusEvent,
    UrgencyLevel,
)
from services.complaints import create_complaint, get_by_code, list_for_farmer
from services.status import (
    ALLOWED_TRANSITIONS,
    InvalidStatusTransitionError,
    MissingStatusNoteError,
    OfficialVerificationError,
    UnauthorizedStatusActorError,
    transition,
)


def _make_sqlite_engine(db_path: str):
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine


@pytest.fixture()
def db_session(tmp_path):
    engine = _make_sqlite_engine(str(tmp_path / "test_phase1.db"))
    SessionFactory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    with SessionFactory() as session:
        yield session
    engine.dispose()


def _seed_farmer_and_convo(db: Session, phone: str = "+919876543210") -> tuple[Farmer, Conversation]:
    farmer = Farmer(phone=phone, name="Ramesh Patil", preferred_lang="mr", district="Pune")
    db.add(farmer)
    db.flush()
    convo = Conversation(farmer_id=farmer.id, channel="whatsapp", lang="mr", stage="CONFIRM")
    db.add(convo)
    db.commit()
    db.refresh(farmer)
    db.refresh(convo)
    return farmer, convo


def test_create_and_lookup_complaint(db_session: Session) -> None:
    farmer, convo = _seed_farmer_and_convo(db_session)
    complaint = create_complaint(
        db_session,
        farmer=farmer,
        conversation=convo,
        category=ComplaintCategory.CROP_INSURANCE,
        slots={"crop": "soybean", "season": "kharif"},
        description="Heavy rain damaged soybean crop.",
        urgency=UrgencyLevel.HIGH,
        channels={"primary": "PMFBY"},
        scheme="PMFBY",
    )

    assert re.match(r"^KS-\d{4}-\d{6}$", complaint.code)
    assert complaint.status == ComplaintStatus.REGISTERED_INTERNAL.value
    assert len(complaint.status_events) == 1
    assert complaint.status_events[0].to_status == ComplaintStatus.REGISTERED_INTERNAL.value
    assert complaint.status_events[0].actor == "system"

    fetched = get_by_code(db_session, complaint.code)
    assert fetched is not None
    assert fetched.id == complaint.id

    farmer_list = list_for_farmer(db_session, farmer.phone)
    assert [c.code for c in farmer_list] == [complaint.code]
    assert list_for_farmer(db_session, "+910000000000") == []


def test_valid_status_chain_resolved_and_rejected(db_session: Session) -> None:
    farmer, convo = _seed_farmer_and_convo(db_session, "+919811111111")
    c1 = create_complaint(
        db_session,
        farmer=farmer,
        conversation=convo,
        category=ComplaintCategory.PM_KISAN,
        slots={"registered": True},
        description="Installment pending",
    )

    transition(c1, ComplaintStatus.READY_FOR_SUBMISSION, actor="system", note="Slots complete")
    transition(
        c1,
        ComplaintStatus.SUBMITTED_OFFICIAL,
        actor="admin:1",
        note="Filed on CPGRAMS",
        official_ref="CPG-2026-1001",
        verified=True,
    )
    transition(
        c1,
        ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
        actor="admin:1",
        note="Acknowledgement slip received",
        official_ref="CPG-2026-1001",
        verified=True,
    )
    transition(
        c1,
        ComplaintStatus.UNDER_REVIEW,
        actor="admin:2",
        note="Forwarded to taluka officer",
        official_ref="CPG-2026-1001",
        verified=True,
    )
    transition(
        c1,
        ComplaintStatus.RESOLVED,
        actor="admin:2",
        note="Installment credited",
        official_ref="CPG-2026-1001",
        verified=True,
    )

    db_session.refresh(c1)
    assert c1.status == ComplaintStatus.RESOLVED.value
    assert [e.to_status for e in c1.status_events] == [
        "REGISTERED_INTERNAL",
        "READY_FOR_SUBMISSION",
        "SUBMITTED_OFFICIAL",
        "ACKNOWLEDGED_OFFICIAL",
        "UNDER_REVIEW",
        "RESOLVED",
    ]

    c2 = create_complaint(
        db_session,
        farmer=farmer,
        conversation=convo,
        category=ComplaintCategory.SEED_FERTILIZER,
        slots={},
        description="Substandard seed",
    )
    transition(c2, ComplaintStatus.READY_FOR_SUBMISSION, actor="admin:1")
    transition(
        c2,
        ComplaintStatus.SUBMITTED_OFFICIAL,
        actor="admin:1",
        official_ref="AGRI-2026-55",
        verified=True,
    )
    transition(
        c2,
        ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
        actor="admin:1",
        note="Received by DAO",
        official_ref="AGRI-2026-55",
        verified=True,
    )
    transition(
        c2,
        ComplaintStatus.UNDER_REVIEW,
        actor="admin:1",
        note="Lab sample checked",
        official_ref="AGRI-2026-55",
        verified=True,
    )
    transition(
        c2,
        ComplaintStatus.REJECTED,
        actor="admin:1",
        note="Outside guarantee period",
        official_ref="AGRI-2026-55",
        verified=True,
    )
    assert c2.status == ComplaintStatus.REJECTED.value


def test_all_invalid_transitions_are_blocked(db_session: Session) -> None:
    farmer, convo = _seed_farmer_and_convo(db_session, "+919822222222")
    all_statuses = list(ComplaintStatus)

    for from_status in all_statuses:
        allowed = ALLOWED_TRANSITIONS[from_status]
        for to_status in all_statuses:
            if to_status in allowed:
                continue
            complaint = create_complaint(
                db_session,
                farmer=farmer,
                conversation=convo,
                category=ComplaintCategory.IRRIGATION_WATER,
                slots={},
                description="Canal water closed",
            )
            # Advance complaint to from_status legitimately
            path_to_status = {
                ComplaintStatus.REGISTERED_INTERNAL: [],
                ComplaintStatus.READY_FOR_SUBMISSION: [ComplaintStatus.READY_FOR_SUBMISSION],
                ComplaintStatus.SUBMITTED_OFFICIAL: [
                    ComplaintStatus.READY_FOR_SUBMISSION,
                    ComplaintStatus.SUBMITTED_OFFICIAL,
                ],
                ComplaintStatus.ACKNOWLEDGED_OFFICIAL: [
                    ComplaintStatus.READY_FOR_SUBMISSION,
                    ComplaintStatus.SUBMITTED_OFFICIAL,
                    ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
                ],
                ComplaintStatus.UNDER_REVIEW: [
                    ComplaintStatus.READY_FOR_SUBMISSION,
                    ComplaintStatus.SUBMITTED_OFFICIAL,
                    ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
                    ComplaintStatus.UNDER_REVIEW,
                ],
                ComplaintStatus.RESOLVED: [
                    ComplaintStatus.READY_FOR_SUBMISSION,
                    ComplaintStatus.SUBMITTED_OFFICIAL,
                    ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
                    ComplaintStatus.UNDER_REVIEW,
                    ComplaintStatus.RESOLVED,
                ],
                ComplaintStatus.REJECTED: [
                    ComplaintStatus.READY_FOR_SUBMISSION,
                    ComplaintStatus.SUBMITTED_OFFICIAL,
                    ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
                    ComplaintStatus.UNDER_REVIEW,
                    ComplaintStatus.REJECTED,
                ],
            }[from_status]

            for step in path_to_status:
                if step == ComplaintStatus.READY_FOR_SUBMISSION:
                    transition(complaint, step, actor="system")
                else:
                    transition(
                        complaint,
                        step,
                        actor="admin:1",
                        note="Valid step",
                        official_ref="REF-123",
                        verified=True,
                    )

            with pytest.raises(InvalidStatusTransitionError):
                transition(
                    complaint,
                    to_status,
                    actor="admin:1",
                    note="Attempt invalid",
                    official_ref="REF-123",
                    verified=True,
                )


def test_system_actor_and_unverified_blocked_from_official_statuses(db_session: Session) -> None:
    farmer, convo = _seed_farmer_and_convo(db_session, "+919833333333")
    complaint = create_complaint(
        db_session,
        farmer=farmer,
        conversation=convo,
        category=ComplaintCategory.CROP_DAMAGE_DISEASE,
        slots={},
        description="Pest attack",
    )
    transition(complaint, ComplaintStatus.READY_FOR_SUBMISSION, actor="system")

    # System actor cannot mark SUBMITTED_OFFICIAL
    with pytest.raises(UnauthorizedStatusActorError):
        transition(
            complaint,
            ComplaintStatus.SUBMITTED_OFFICIAL,
            actor="system",
            official_ref="GOV-1",
            verified=True,
        )

    # Empty admin id blocked
    with pytest.raises(UnauthorizedStatusActorError):
        transition(
            complaint,
            ComplaintStatus.SUBMITTED_OFFICIAL,
            actor="admin:",
            official_ref="GOV-1",
            verified=True,
        )

    # Farmer actor blocked
    with pytest.raises(UnauthorizedStatusActorError):
        transition(
            complaint,
            ComplaintStatus.SUBMITTED_OFFICIAL,
            actor="farmer",
            official_ref="GOV-1",
            verified=True,
        )

    # Unverified blocked
    with pytest.raises(OfficialVerificationError):
        transition(
            complaint,
            ComplaintStatus.SUBMITTED_OFFICIAL,
            actor="admin:1",
            official_ref="GOV-1",
            verified=False,
        )

    # Empty official_ref blocked
    with pytest.raises(OfficialVerificationError):
        transition(
            complaint,
            ComplaintStatus.SUBMITTED_OFFICIAL,
            actor="admin:1",
            official_ref="   ",
            verified=True,
        )

    # Advance to SUBMITTED_OFFICIAL legitimately, then verify note required for ACKNOWLEDGED_OFFICIAL
    transition(
        complaint,
        ComplaintStatus.SUBMITTED_OFFICIAL,
        actor="admin:1",
        official_ref="GOV-1",
        verified=True,
    )
    with pytest.raises(MissingStatusNoteError):
        transition(
            complaint,
            ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
            actor="admin:1",
            note="   ",
            official_ref="GOV-1",
            verified=True,
        )


def test_db_check_and_triggers_block_unverified_official_status(db_session: Session) -> None:
    farmer, convo = _seed_farmer_and_convo(db_session, "+919844444444")
    complaint = create_complaint(
        db_session,
        farmer=farmer,
        conversation=convo,
        category=ComplaintCategory.PM_KISAN,
        slots={},
        description="Direct DB tamper test",
    )

    # Raw SQL UPDATE attempting to bypass service layer into SUBMITTED_OFFICIAL must fail at DB trigger
    with pytest.raises(IntegrityError):
        db_session.execute(
            text("UPDATE complaints SET status = 'SUBMITTED_OFFICIAL' WHERE id = :cid"),
            {"cid": complaint.id},
        )
        db_session.flush()
    db_session.rollback()

    # Raw SQL INSERT of a Complaint directly in SUBMITTED_OFFICIAL must fail at DB trigger
    with pytest.raises(IntegrityError):
        db_session.execute(
            text(
                "INSERT INTO complaints (code, farmer_id, category, description, slots, urgency, recommended_channels, status, created_at, updated_at) "
                "VALUES ('KS-2026-999999', :fid, 'PM_KISAN', 'tamper', '{}', 'LOW', '{}', 'SUBMITTED_OFFICIAL', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {"fid": farmer.id},
        )
        db_session.flush()
    db_session.rollback()

    # CHECK constraint on status_events blocks an unverified official event row
    bad_event = StatusEvent(
        complaint_id=complaint.id,
        from_status="READY_FOR_SUBMISSION",
        to_status="SUBMITTED_OFFICIAL",
        actor="system",
        note="Forged",
        official_ref=None,
        verified=False,
    )
    db_session.add(bad_event)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_complaint_code_uniqueness_under_concurrency(tmp_path) -> None:
    engine = _make_sqlite_engine(str(tmp_path / "concurrent_codes.db"))
    SessionFactory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    with SessionFactory() as setup_db:
        farmer = Farmer(phone="+919855555555", name="Concurrent Farmer", preferred_lang="mr")
        setup_db.add(farmer)
        setup_db.commit()
        farmer_id = farmer.id

    def _create_one(idx: int) -> str:
        with SessionFactory() as thread_db:
            complaint = create_complaint(
                thread_db,
                farmer=farmer_id,
                conversation=None,
                category=ComplaintCategory.SEED_FERTILIZER,
                slots={"idx": idx},
                description=f"Concurrent complaint {idx}",
            )
            return complaint.code

    with ThreadPoolExecutor(max_workers=16) as pool:
        codes = list(pool.map(_create_one, range(50)))

    engine.dispose()

    assert len(codes) == 50
    assert len(set(codes)) == 50
    assert all(re.match(r"^KS-\d{4}-\d{6}$", code) for code in codes)
    sequences = sorted(int(code.split("-")[-1]) for code in codes)
    assert sequences == list(range(1, 51))
