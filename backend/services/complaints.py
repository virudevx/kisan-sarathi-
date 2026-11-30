"""Complaint creation, race-safe code generation, and lookup services."""

from datetime import datetime, timezone
import time
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models import (
    Complaint,
    ComplaintCategory,
    ComplaintStatus,
    Conversation,
    Farmer,
    StatusEvent,
    UrgencyLevel,
)


def _next_sequence_number(db: Session, year: int) -> int:
    """Return the next sequential integer for complaint codes in a race-safe way."""
    bind = db.get_bind()
    dialect_name = bind.dialect.name if bind is not None else "sqlite"

    if dialect_name == "postgresql":
        return int(db.execute(text("SELECT nextval('complaint_code_seq')")).scalar_one())

    # Atomic counter row for SQLite/other dialects without native CREATE SEQUENCE
    upsert_sql = text(
        """
        INSERT INTO complaint_sequences (year, last_seq)
        VALUES (:year, 1)
        ON CONFLICT(year) DO UPDATE
        SET last_seq = complaint_sequences.last_seq + 1
        RETURNING last_seq
        """
    )
    max_attempts = 15
    for attempt in range(max_attempts):
        try:
            return int(db.execute(upsert_sql, {"year": year}).scalar_one())
        except OperationalError as exc:
            msg = str(exc).lower()
            if ("locked" in msg or "busy" in msg) and attempt < max_attempts - 1:
                time.sleep(0.01 * (attempt + 1))
                continue
            raise
    raise RuntimeError("Failed to allocate complaint sequence number")


def generate_code(db: Session, year: int | None = None) -> str:
    """Generate a unique, sequential complaint code in format KS-YYYY-NNNNNN."""
    target_year = year or datetime.now(timezone.utc).year
    seq_num = _next_sequence_number(db, target_year)
    return f"KS-{target_year}-{seq_num:06d}"


def create_complaint(
    db: Session,
    farmer: Farmer | int,
    conversation: Conversation | int | None,
    category: ComplaintCategory | str,
    slots: dict[str, Any] | None,
    description: str,
    urgency: UrgencyLevel | str = UrgencyLevel.MEDIUM,
    channels: dict[str, Any] | list[Any] | None = None,
    scheme: str | None = None,
    summary: str | None = None,
    formal_text: str | None = None,
    commit: bool = True,
) -> Complaint:
    """Create a complaint in REGISTERED_INTERNAL status with an initial status_events row."""
    farmer_id = farmer.id if isinstance(farmer, Farmer) else int(farmer)
    conversation_id = (
        conversation.id
        if isinstance(conversation, Conversation)
        else (int(conversation) if conversation is not None else None)
    )
    category_val = category.value if isinstance(category, ComplaintCategory) else str(category)
    urgency_val = urgency.value if isinstance(urgency, UrgencyLevel) else str(urgency)
    channels_val = channels if isinstance(channels, dict) else {"channels": channels or []}

    max_attempts = 15
    for attempt in range(max_attempts):
        try:
            code = generate_code(db)
            complaint = Complaint(
                code=code,
                farmer_id=farmer_id,
                conversation_id=conversation_id,
                category=category_val,
                scheme=scheme,
                description=description,
                summary=summary,
                formal_text=formal_text,
                slots=dict(slots or {}),
                urgency=urgency_val,
                recommended_channels=channels_val,
                status=ComplaintStatus.REGISTERED_INTERNAL.value,
            )
            db.add(complaint)
            db.flush()

            initial_event = StatusEvent(
                complaint_id=complaint.id,
                from_status=None,
                to_status=ComplaintStatus.REGISTERED_INTERNAL.value,
                actor="system",
                note="Registered with Kisan Saathi only - not yet submitted to the government.",
                official_ref=None,
                verified=False,
            )
            db.add(initial_event)
            db.flush()

            if commit:
                db.commit()
                db.refresh(complaint)
            return complaint
        except OperationalError as exc:
            db.rollback()
            msg = str(exc).lower()
            if ("locked" in msg or "busy" in msg) and attempt < max_attempts - 1:
                time.sleep(0.015 * (attempt + 1))
                continue
            raise

    raise RuntimeError("Failed to create complaint after retries")


def get_by_code(db: Session, code: str) -> Complaint | None:
    """Fetch a complaint by its unique KS-YYYY-NNNNNN code."""
    stmt = select(Complaint).where(Complaint.code == code)
    return db.scalar(stmt)


def list_for_farmer(db: Session, phone: str) -> list[Complaint]:
    """List all complaints belonging to a farmer's phone number, newest first."""
    stmt = (
        select(Complaint)
        .join(Farmer, Complaint.farmer_id == Farmer.id)
        .where(Farmer.phone == phone)
        .order_by(Complaint.created_at.desc(), Complaint.id.desc())
    )
    return list(db.scalars(stmt).all())
