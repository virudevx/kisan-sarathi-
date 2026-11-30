"""Enforced complaint status machine preserving the Kisan Saathi honesty rule."""

from sqlalchemy.orm import Session, object_session

from app.models import Complaint, ComplaintStatus, OFFICIAL_STATUSES, StatusEvent


class StatusTransitionError(ValueError):
    """Base error raised when a complaint status transition violates state-machine rules."""


class InvalidStatusTransitionError(StatusTransitionError):
    """Raised when from_status -> to_status is not permitted by the status machine."""


class UnauthorizedStatusActorError(StatusTransitionError):
    """Raised when a non-admin actor attempts an admin-only status transition."""


class OfficialVerificationError(StatusTransitionError):
    """Raised when official_ref or verified=True is missing for an official status."""


class MissingStatusNoteError(StatusTransitionError):
    """Raised when a required note is omitted for post-submission status transitions."""


ALLOWED_TRANSITIONS: dict[ComplaintStatus, set[ComplaintStatus]] = {
    ComplaintStatus.REGISTERED_INTERNAL: {ComplaintStatus.READY_FOR_SUBMISSION},
    ComplaintStatus.READY_FOR_SUBMISSION: {ComplaintStatus.SUBMITTED_OFFICIAL},
    ComplaintStatus.SUBMITTED_OFFICIAL: {ComplaintStatus.ACKNOWLEDGED_OFFICIAL},
    ComplaintStatus.ACKNOWLEDGED_OFFICIAL: {ComplaintStatus.UNDER_REVIEW},
    ComplaintStatus.UNDER_REVIEW: {ComplaintStatus.RESOLVED, ComplaintStatus.REJECTED},
    ComplaintStatus.RESOLVED: set(),
    ComplaintStatus.REJECTED: set(),
}

NOTE_REQUIRED_STATUSES: set[ComplaintStatus] = {
    ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
    ComplaintStatus.UNDER_REVIEW,
    ComplaintStatus.RESOLVED,
    ComplaintStatus.REJECTED,
}

STATUS_MEANINGS: dict[str, str] = {
    ComplaintStatus.REGISTERED_INTERNAL.value: (
        "Registered with Kisan Saathi only - not yet submitted to the government."
    ),
    ComplaintStatus.READY_FOR_SUBMISSION.value: (
        "Details complete and ready for submission - not yet submitted to the government."
    ),
    ComplaintStatus.SUBMITTED_OFFICIAL.value: (
        "Submitted to the official government portal with a verified reference."
    ),
    ComplaintStatus.ACKNOWLEDGED_OFFICIAL.value: (
        "Acknowledged by the government department with an official reference."
    ),
    ComplaintStatus.UNDER_REVIEW.value: (
        "Under review by the concerned government department."
    ),
    ComplaintStatus.RESOLVED.value: (
        "Marked resolved with verified official confirmation."
    ),
    ComplaintStatus.REJECTED.value: (
        "Marked rejected with verified official confirmation."
    ),
}


def _is_admin_actor(actor: str) -> bool:
    if not isinstance(actor, str) or not actor.startswith("admin:"):
        return False
    admin_id = actor.split(":", 1)[1].strip()
    return len(admin_id) > 0


def transition(
    complaint: Complaint,
    to_status: ComplaintStatus | str,
    actor: str,
    note: str | None = None,
    official_ref: str | None = None,
    verified: bool = False,
    db: Session | None = None,
    commit: bool = True,
) -> StatusEvent:
    """Validate and apply a complaint status transition, recording a StatusEvent row.

    Enforces:
    1. Valid state-machine edge from current complaint.status to to_status.
    2. REGISTERED_INTERNAL -> READY_FOR_SUBMISSION allows actor == 'system' or 'admin:<id>'.
    3. SUBMITTED_OFFICIAL and later require actor starting with 'admin:',
       a non-empty official_ref string, and verified=True.
    4. ACKNOWLEDGED_OFFICIAL, UNDER_REVIEW, RESOLVED, REJECTED also require a non-empty note.
    """
    session = db or object_session(complaint)
    if session is None:
        raise RuntimeError("Complaint is not bound to a SQLAlchemy Session; pass db=...")

    try:
        current_status = ComplaintStatus(complaint.status)
    except ValueError as exc:
        raise InvalidStatusTransitionError(f"Unknown current status: {complaint.status}") from exc

    try:
        target_status = (
            to_status if isinstance(to_status, ComplaintStatus) else ComplaintStatus(to_status)
        )
    except ValueError as exc:
        raise InvalidStatusTransitionError(f"Unknown target status: {to_status}") from exc

    if target_status not in ALLOWED_TRANSITIONS[current_status]:
        raise InvalidStatusTransitionError(
            f"Transition {current_status.value} -> {target_status.value} is not allowed"
        )

    if not isinstance(actor, str) or not actor.strip():
        raise UnauthorizedStatusActorError("Actor must be a non-empty string")

    if target_status == ComplaintStatus.READY_FOR_SUBMISSION:
        if actor != "system" and not _is_admin_actor(actor):
            raise UnauthorizedStatusActorError(
                "READY_FOR_SUBMISSION requires actor 'system' or 'admin:<id>'"
            )

    clean_ref = official_ref.strip() if isinstance(official_ref, str) else ""
    clean_note = note.strip() if isinstance(note, str) else ""

    if target_status.value in OFFICIAL_STATUSES:
        if not _is_admin_actor(actor):
            raise UnauthorizedStatusActorError(
                f"Status {target_status.value} requires an admin actor ('admin:<id>'), got {actor!r}"
            )
        if verified is not True:
            raise OfficialVerificationError(
                f"Status {target_status.value} requires verified=True"
            )
        if not clean_ref:
            raise OfficialVerificationError(
                f"Status {target_status.value} requires a non-empty official_ref"
            )
        if target_status in NOTE_REQUIRED_STATUSES and not clean_note:
            raise MissingStatusNoteError(
                f"Status {target_status.value} requires a non-empty note"
            )

    event_row = StatusEvent(
        complaint_id=complaint.id,
        from_status=current_status.value,
        to_status=target_status.value,
        actor=actor.strip(),
        note=clean_note or None,
        official_ref=clean_ref or None,
        verified=bool(verified),
    )
    session.add(event_row)
    session.flush()

    complaint.status = target_status.value
    session.flush()

    if commit:
        session.commit()
        session.refresh(complaint)
        session.refresh(event_row)

    return event_row
