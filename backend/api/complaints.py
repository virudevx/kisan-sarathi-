"""Public farmer-safe complaint status lookup endpoint."""

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ComplaintStatus, OFFICIAL_STATUSES
from services.complaints import get_by_code
from services.status import STATUS_MEANINGS

router = APIRouter(tags=["complaints"])


def _normalize_phone(phone: str) -> str:
    cleaned = re.sub(r"[\s()-]+", "", phone.strip())
    return cleaned if cleaned.startswith("+") else f"+{cleaned}"


@router.get("/api/complaints/{code}")
def get_public_complaint_status(
    code: str,
    phone: str = Query(..., description="Registered farmer phone number"),
    db: Session = Depends(get_db),
) -> dict:
    """Return status and farmer-safe fields only when the phone number matches the complaint owner."""
    complaint = get_by_code(db, code.strip().upper())
    if complaint is None or complaint.farmer is None:
        raise HTTPException(status_code=404, detail="Complaint not found")

    if _normalize_phone(complaint.farmer.phone) != _normalize_phone(phone):
        # Return 404 to avoid leaking existence of another farmer's complaint code
        raise HTTPException(status_code=404, detail="Complaint not found")

    verified_official_ref = None
    for ev in reversed(complaint.status_events):
        if ev.verified and ev.official_ref:
            verified_official_ref = ev.official_ref
            break

    is_official = complaint.status in OFFICIAL_STATUSES and verified_official_ref is not None
    disclaimer = (
        f"Verified official status ({complaint.status}) with reference {verified_official_ref}."
        if is_official
        else "Registered with Kisan Saathi, not yet submitted to the government."
    )

    return {
        "code": complaint.code,
        "category": complaint.category,
        "scheme": complaint.scheme,
        "status": complaint.status,
        "status_meaning": STATUS_MEANINGS.get(complaint.status, complaint.status),
        "urgency": complaint.urgency,
        "official_ref": verified_official_ref,
        "is_official_submission": is_official,
        "disclaimer": disclaimer,
        "recommended_channels": complaint.recommended_channels,
        "created_at": complaint.created_at.isoformat(),
        "updated_at": complaint.updated_at.isoformat(),
    }
