"""SQLAlchemy ORM models and DB-level integrity constraints for Kisan Saathi."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    DDL,
    Float,
    ForeignKey,
    Integer,
    Sequence,
    String,
    Text,
    event,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


JSONType = JSON().with_variant(JSONB(), "postgresql")


class ChannelType(str, Enum):
    VOICE = "voice"
    WHATSAPP = "whatsapp"
    WEB = "web"


class MessageRole(str, Enum):
    FARMER = "farmer"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ComplaintCategory(str, Enum):
    SEED_FERTILIZER = "SEED_FERTILIZER"
    CROP_INSURANCE = "CROP_INSURANCE"
    PM_KISAN = "PM_KISAN"
    IRRIGATION_WATER = "IRRIGATION_WATER"
    CROP_DAMAGE_DISEASE = "CROP_DAMAGE_DISEASE"


class UrgencyLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ComplaintStatus(str, Enum):
    """Ordered complaint lifecycle statuses."""

    REGISTERED_INTERNAL = "REGISTERED_INTERNAL"
    READY_FOR_SUBMISSION = "READY_FOR_SUBMISSION"
    SUBMITTED_OFFICIAL = "SUBMITTED_OFFICIAL"
    ACKNOWLEDGED_OFFICIAL = "ACKNOWLEDGED_OFFICIAL"
    UNDER_REVIEW = "UNDER_REVIEW"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"


OFFICIAL_STATUSES: tuple[str, ...] = (
    ComplaintStatus.SUBMITTED_OFFICIAL.value,
    ComplaintStatus.ACKNOWLEDGED_OFFICIAL.value,
    ComplaintStatus.UNDER_REVIEW.value,
    ComplaintStatus.RESOLVED.value,
    ComplaintStatus.REJECTED.value,
)

complaint_code_seq = Sequence("complaint_code_seq", start=1, increment=1, metadata=Base.metadata)


class ComplaintSequence(Base):
    """Per-year atomic counter fallback for dialects without CREATE SEQUENCE (e.g. SQLite)."""

    __tablename__ = "complaint_sequences"

    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Farmer(Base):
    __tablename__ = "farmers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    preferred_lang: Mapped[str] = mapped_column(String(8), nullable=False, default="mr")
    village: Mapped[str | None] = mapped_column(String(150), nullable=True)
    taluka: Mapped[str | None] = mapped_column(String(150), nullable=True)
    district: Mapped[str | None] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    conversations: Mapped[list["Conversation"]] = relationship(back_populates="farmer")
    complaints: Mapped[list["Complaint"]] = relationship(back_populates="farmer")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="farmer")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    farmer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("farmers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    lang: Mapped[str] = mapped_column(String(8), nullable=False, default="mr")
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="GREETING")
    category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    slots: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    farmer: Mapped["Farmer"] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(back_populates="conversation")
    complaints: Mapped[list["Complaint"]] = relationship(back_populates="conversation")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    media_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    stt_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class Complaint(Base):
    __tablename__ = "complaints"
    __table_args__ = (
        CheckConstraint(
            "status IN ("
            "'REGISTERED_INTERNAL', 'READY_FOR_SUBMISSION', "
            "'SUBMITTED_OFFICIAL', 'ACKNOWLEDGED_OFFICIAL', "
            "'UNDER_REVIEW', 'RESOLVED', 'REJECTED'"
            ")",
            name="ck_complaints_valid_status",
        ),
        CheckConstraint(
            "urgency IN ('LOW', 'MEDIUM', 'HIGH')",
            name="ck_complaints_valid_urgency",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    farmer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("farmers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    conversation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("conversations.id", ondelete="SET NULL"), index=True, nullable=True
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    scheme: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    formal_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    slots: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    urgency: Mapped[str] = mapped_column(
        String(16), nullable=False, default=UrgencyLevel.MEDIUM.value
    )
    recommended_channels: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ComplaintStatus.REGISTERED_INTERNAL.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    farmer: Mapped["Farmer"] = relationship(back_populates="complaints")
    conversation: Mapped["Conversation | None"] = relationship(back_populates="complaints")
    evidence_items: Mapped[list["Evidence"]] = relationship(back_populates="complaint")
    status_events: Mapped[list["StatusEvent"]] = relationship(
        back_populates="complaint", order_by="StatusEvent.id"
    )
    notifications: Mapped[list["Notification"]] = relationship(back_populates="complaint")


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    complaint_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("complaints.id", ondelete="CASCADE"), index=True, nullable=True
    )
    conversation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("conversations.id", ondelete="SET NULL"), index=True, nullable=True
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    mime: Mapped[str] = mapped_column(String(128), nullable=False)
    extracted: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    confirmed_by_farmer: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    complaint: Mapped["Complaint | None"] = relationship(back_populates="evidence_items")


class StatusEvent(Base):
    __tablename__ = "status_events"
    __table_args__ = (
        CheckConstraint(
            "(to_status NOT IN ("
            "'SUBMITTED_OFFICIAL', 'ACKNOWLEDGED_OFFICIAL', "
            "'UNDER_REVIEW', 'RESOLVED', 'REJECTED'"
            ")) OR ("
            "verified = true "
            "AND official_ref IS NOT NULL "
            "AND length(trim(official_ref)) > 0 "
            "AND actor LIKE 'admin:%'"
            ")",
            name="ck_status_events_official_requires_verified",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    complaint_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("complaints.id", ondelete="CASCADE"), index=True, nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    official_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    complaint: Mapped["Complaint"] = relationship(back_populates="status_events")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    complaint_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("complaints.id", ondelete="CASCADE"), index=True, nullable=False
    )
    farmer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("farmers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    template: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    complaint: Mapped["Complaint"] = relationship(back_populates="notifications")
    farmer: Mapped["Farmer"] = relationship(back_populates="notifications")


class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="admin")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class ProcessedWebhookMessage(Base):
    """Tracks inbound webhook message IDs to ensure idempotent deduplication."""

    __tablename__ = "processed_webhook_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(24), nullable=False, default="meta")
    message_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    farmer_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


# ---------------------------------------------------------------------------
# DB-level triggers ensuring no complaint can hold an official status without
# a verified admin status_event with a non-empty official_ref.
# ---------------------------------------------------------------------------

_OFFICIAL_STATUS_LIST_SQL = (
    "'SUBMITTED_OFFICIAL', 'ACKNOWLEDGED_OFFICIAL', 'UNDER_REVIEW', 'RESOLVED', 'REJECTED'"
)

_SQLITE_TRIGGER_INSERT = DDL(
    f"""
    CREATE TRIGGER IF NOT EXISTS trg_complaints_official_insert
    BEFORE INSERT ON complaints
    WHEN NEW.status IN ({_OFFICIAL_STATUS_LIST_SQL})
    BEGIN
        SELECT RAISE(ABORT, 'Official status requires a verified admin status_event with official_ref')
        WHERE NOT EXISTS (
            SELECT 1 FROM status_events
            WHERE complaint_id = NEW.id
              AND to_status = NEW.status
              AND verified = 1
              AND official_ref IS NOT NULL
              AND length(trim(official_ref)) > 0
              AND actor LIKE 'admin:%%'
        );
    END;
    """
)

_SQLITE_TRIGGER_UPDATE = DDL(
    f"""
    CREATE TRIGGER IF NOT EXISTS trg_complaints_official_update
    BEFORE UPDATE OF status ON complaints
    WHEN NEW.status IN ({_OFFICIAL_STATUS_LIST_SQL})
    BEGIN
        SELECT RAISE(ABORT, 'Official status requires a verified admin status_event with official_ref')
        WHERE NOT EXISTS (
            SELECT 1 FROM status_events
            WHERE complaint_id = NEW.id
              AND to_status = NEW.status
              AND verified = 1
              AND official_ref IS NOT NULL
              AND length(trim(official_ref)) > 0
              AND actor LIKE 'admin:%%'
        );
    END;
    """
)

_PG_TRIGGER_FN = DDL(
    f"""
    CREATE OR REPLACE FUNCTION enforce_official_status_event()
    RETURNS TRIGGER AS $$
    BEGIN
        IF NEW.status IN ({_OFFICIAL_STATUS_LIST_SQL}) THEN
            IF NOT EXISTS (
                SELECT 1 FROM status_events
                WHERE complaint_id = NEW.id
                  AND to_status = NEW.status
                  AND verified = TRUE
                  AND official_ref IS NOT NULL
                  AND length(trim(official_ref)) > 0
                  AND actor LIKE 'admin:%%'
            ) THEN
                RAISE EXCEPTION 'Official status %% requires a verified admin status_event with official_ref', NEW.status;
            END IF;
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;

    DROP TRIGGER IF EXISTS trg_complaints_official_status ON complaints;
    CREATE TRIGGER trg_complaints_official_status
    BEFORE INSERT OR UPDATE OF status ON complaints
    FOR EACH ROW EXECUTE FUNCTION enforce_official_status_event();
    """
)

event.listen(
    Complaint.__table__,
    "after_create",
    _SQLITE_TRIGGER_INSERT.execute_if(dialect="sqlite"),
)
event.listen(
    Complaint.__table__,
    "after_create",
    _SQLITE_TRIGGER_UPDATE.execute_if(dialect="sqlite"),
)
event.listen(
    Complaint.__table__,
    "after_create",
    _PG_TRIGGER_FN.execute_if(dialect="postgresql"),
)
