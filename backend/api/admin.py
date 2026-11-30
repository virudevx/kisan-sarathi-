"""Protected admin endpoints for listing, inspecting, and updating complaints."""

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session

from api.auth import get_current_admin
from app.db import get_db
from app.models import AdminUser, Complaint, Farmer, Message, OFFICIAL_STATUSES
from app.storage import generate_signed_url
from services.complaints import get_by_code
from services.status import ALLOWED_TRANSITIONS, STATUS_MEANINGS, StatusTransitionError, transition

router = APIRouter(tags=["admin"])


class StatusUpdateRequest(BaseModel):
    to_status: str
    note: str | None = None
    official_ref: str | None = None
    verified: bool = False


def get_signed_url_dep() -> Callable[[str, int], str]:
    return generate_signed_url


@router.get("/api/admin/complaints")
def list_admin_complaints(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    urgency: str | None = Query(default=None),
    search: str | None = Query(default=None, description="Search by code, phone, village, or farmer name"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(get_current_admin),
) -> dict:
    """List complaints with optional filters and search, prioritized HIGH urgency first."""
    stmt = select(Complaint).join(Farmer, Complaint.farmer_id == Farmer.id)

    if status:
        stmt = stmt.where(Complaint.status == status.strip().upper())
    if category:
        stmt = stmt.where(Complaint.category == category.strip().upper())
    if urgency:
        stmt = stmt.where(Complaint.urgency == urgency.strip().upper())
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Complaint.code.ilike(q),
                Farmer.phone.ilike(q),
                Farmer.village.ilike(q),
                Farmer.district.ilike(q),
                Farmer.name.ilike(q),
            )
        )

    urgency_rank = case(
        (Complaint.urgency == "HIGH", 0),
        (Complaint.urgency == "MEDIUM", 1),
        else_=2,
    )
    stmt = stmt.order_by(urgency_rank.asc(), Complaint.created_at.desc(), Complaint.id.desc())
    all_rows = list(db.scalars(stmt).all())
    paged = all_rows[offset : offset + limit]

    items = [
        {
            "id": c.id,
            "code": c.code,
            "category": c.category,
            "scheme": c.scheme,
            "urgency": c.urgency,
            "status": c.status,
            "status_meaning": STATUS_MEANINGS.get(c.status, c.status),
            "is_official_submission": c.status in OFFICIAL_STATUSES,
            "farmer": {
                "id": c.farmer.id,
                "name": c.farmer.name,
                "phone": c.farmer.phone,
                "village": c.farmer.village,
                "taluka": c.farmer.taluka,
                "district": c.farmer.district,
                "preferred_lang": c.farmer.preferred_lang,
            },
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in paged
    ]
    return {"items": items, "total": len(all_rows)}


@router.get("/api/admin/complaints/{code}")
def get_admin_complaint_detail(
    code: str,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(get_current_admin),
    sign_url: Callable[[str, int], str] = Depends(get_signed_url_dep),
) -> dict:
    """Return full complaint detail including signed evidence URLs, status timeline, and transcript."""
    complaint = get_by_code(db, code.strip().upper())
    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")

    transcript: list[dict] = []
    if complaint.conversation_id is not None:
        msgs = db.scalars(
            select(Message)
            .where(Message.conversation_id == complaint.conversation_id)
            .order_by(Message.id.asc())
        ).all()
        transcript = [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "media_id": m.media_id,
                "stt_confidence": m.stt_confidence,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ]

    evidence_list = [
        {
            "id": ev.id,
            "kind": ev.kind,
            "mime": ev.mime,
            "storage_key": ev.storage_key,
            "signed_url": sign_url(ev.storage_key, 3600),
            "extracted": ev.extracted,
            "confirmed_by_farmer": ev.confirmed_by_farmer,
            "created_at": ev.created_at.isoformat(),
        }
        for ev in complaint.evidence_items
    ]

    events_list = [
        {
            "id": ev.id,
            "from_status": ev.from_status,
            "to_status": ev.to_status,
            "actor": ev.actor,
            "note": ev.note,
            "official_ref": ev.official_ref,
            "verified": ev.verified,
            "created_at": ev.created_at.isoformat(),
        }
        for ev in complaint.status_events
    ]

    allowed_next = sorted(s.value for s in ALLOWED_TRANSITIONS.get(
        next(k for k in ALLOWED_TRANSITIONS if k.value == complaint.status),
        set(),
    ))

    return {
        "id": complaint.id,
        "code": complaint.code,
        "category": complaint.category,
        "scheme": complaint.scheme,
        "description": complaint.description,
        "summary": complaint.summary,
        "formal_text": complaint.formal_text,
        "slots": complaint.slots,
        "urgency": complaint.urgency,
        "status": complaint.status,
        "status_meaning": STATUS_MEANINGS.get(complaint.status, complaint.status),
        "is_official_submission": complaint.status in OFFICIAL_STATUSES,
        "allowed_next_statuses": allowed_next,
        "recommended_channels": complaint.recommended_channels,
        "farmer": {
            "id": complaint.farmer.id,
            "name": complaint.farmer.name,
            "phone": complaint.farmer.phone,
            "village": complaint.farmer.village,
            "taluka": complaint.farmer.taluka,
            "district": complaint.farmer.district,
            "preferred_lang": complaint.farmer.preferred_lang,
        },
        "evidence": evidence_list,
        "status_events": events_list,
        "conversation_transcript": transcript,
        "created_at": complaint.created_at.isoformat(),
        "updated_at": complaint.updated_at.isoformat(),
    }


@router.post("/api/admin/complaints/{code}/status")
def update_admin_complaint_status(
    code: str,
    body: StatusUpdateRequest,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(get_current_admin),
) -> dict:
    """Transition a complaint's status while strictly enforcing honesty & verification rules."""
    complaint = get_by_code(db, code.strip().upper())
    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")

    try:
        event_row = transition(
            complaint,
            to_status=body.to_status.strip().upper(),
            actor=f"admin:{admin.id}",
            note=body.note,
            official_ref=body.official_ref,
            verified=body.verified,
            db=db,
        )
    except StatusTransitionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {
        "code": complaint.code,
        "status": complaint.status,
        "status_meaning": STATUS_MEANINGS.get(complaint.status, complaint.status),
        "event": {
            "id": event_row.id,
            "from_status": event_row.from_status,
            "to_status": event_row.to_status,
            "actor": event_row.actor,
            "note": event_row.note,
            "official_ref": event_row.official_ref,
            "verified": event_row.verified,
            "created_at": event_row.created_at.isoformat(),
        },
    }
