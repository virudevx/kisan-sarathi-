"""Seed demo data: 3 farmers, 8 complaints across all 5 categories, evidence, and admin user."""

import argparse
from pathlib import Path
import sys
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.auth import ensure_bootstrap_admin
from app.db import Base, SessionLocal, engine
from app.models import (
    Complaint,
    ComplaintCategory,
    ComplaintStatus,
    Conversation,
    Evidence,
    Farmer,
    Message,
    UrgencyLevel,
)
from app.storage import upload_bytes
from services.complaints import create_complaint
from services.docs import finalize_complaint
from services.routing import get_routing
from services.status import transition

# Valid 1x1 green PNG bytes for sample evidence attachments
_SAMPLE_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xd0\x9c\x90"
    b"\x00\x00\x02\x05\x01\x02\xa7\x8c\x91\x0e\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _advance_to(
    db: Session,
    complaint: Complaint,
    target_status: ComplaintStatus,
    admin_id: int,
    official_ref: str | None = None,
) -> None:
    chain = [
        ComplaintStatus.READY_FOR_SUBMISSION,
        ComplaintStatus.SUBMITTED_OFFICIAL,
        ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
        ComplaintStatus.UNDER_REVIEW,
        ComplaintStatus.RESOLVED,
        ComplaintStatus.REJECTED,
    ]
    if target_status == ComplaintStatus.REGISTERED_INTERNAL:
        return
    if target_status == ComplaintStatus.REJECTED:
        steps = [
            ComplaintStatus.READY_FOR_SUBMISSION,
            ComplaintStatus.SUBMITTED_OFFICIAL,
            ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
            ComplaintStatus.UNDER_REVIEW,
            ComplaintStatus.REJECTED,
        ]
    else:
        idx = chain.index(target_status)
        steps = chain[: idx + 1]

    for step in steps:
        if step == ComplaintStatus.READY_FOR_SUBMISSION:
            transition(complaint, step, actor="system", note="Required details verified", db=db)
        else:
            transition(
                complaint,
                step,
                actor=f"admin:{admin_id}",
                note=f"Demo official update -> {step.value}",
                official_ref=official_ref or f"GOV-2026-{complaint.id:04d}",
                verified=True,
                db=db,
            )


def seed_demo_data(db: Session, *, upload_to_storage: bool = True) -> dict[str, Any]:
    """Create 3 farmers and 8 complaints across all 5 categories idempotently."""
    admin = ensure_bootstrap_admin(db)
    admin_id = admin.id if admin else 1

    existing_demo = db.scalar(select(Farmer).where(Farmer.phone == "+919822000101"))
    if existing_demo is not None and len(existing_demo.complaints) > 0:
        total_farmers = db.query(Farmer).count()
        total_complaints = db.query(Complaint).count()
        return {
            "skipped": True,
            "farmers": total_farmers,
            "complaints": total_complaints,
        }

    farmers_spec = [
        {
            "phone": "+919822000101",
            "name": "विठ्ठल बळीराम पाटील",
            "preferred_lang": "mr",
            "village": "किल्लारी",
            "taluka": "औसा",
            "district": "लातूर",
        },
        {
            "phone": "+919822000102",
            "name": "रामप्रसाद शिवराम वर्मा",
            "preferred_lang": "hi",
            "village": "पिंपलगांव",
            "taluka": "निफाड़",
            "district": "नासिक",
        },
        {
            "phone": "+919822000103",
            "name": "Suresh Tukaram Kale",
            "preferred_lang": "en",
            "village": "Loni",
            "taluka": "Rahata",
            "district": "Ahmednagar",
        },
    ]

    farmers: list[Farmer] = []
    for f_data in farmers_spec:
        farmer = db.scalar(select(Farmer).where(Farmer.phone == f_data["phone"]))
        if farmer is None:
            farmer = Farmer(**f_data)
            db.add(farmer)
            db.flush()
        farmers.append(farmer)

    complaints_spec = [
        # 1. CROP_INSURANCE - HIGH - REGISTERED_INTERNAL
        (
            farmers[0],
            "voice",
            ComplaintCategory.CROP_INSURANCE,
            UrgencyLevel.HIGH,
            ComplaintStatus.REGISTERED_INTERNAL,
            None,
            {
                "farmer_name": farmers[0].name,
                "district": farmers[0].district,
                "taluka": farmers[0].taluka,
                "village": farmers[0].village,
                "problem_description": "अवकाळी पावसामुळे सोयाबीन पिकाचे ७०% नुकसान झाले आहे.",
                "crop": "soybean",
                "season": "kharif",
                "loss_date": "2026-10-14",
                "application_or_claim_number": "PMFBY-MH-44021",
            },
            True,
        ),
        # 2. SEED_FERTILIZER - HIGH - READY_FOR_SUBMISSION
        (
            farmers[0],
            "whatsapp",
            ComplaintCategory.SEED_FERTILIZER,
            UrgencyLevel.HIGH,
            ComplaintStatus.READY_FOR_SUBMISSION,
            None,
            {
                "farmer_name": farmers[0].name,
                "district": farmers[0].district,
                "taluka": farmers[0].taluka,
                "village": farmers[0].village,
                "problem_description": "खरेदी केलेले बियाणे पेरणीनंतर उगवले नाही.",
                "product_name": "Mahabeej JS-335",
                "seller_shop": "Kisan Krishi Kendra Ausa",
                "purchase_date": "2026-06-12",
                "batch_number": "MB-2026-B77",
            },
            True,
        ),
        # 3. PM_KISAN - MEDIUM - SUBMITTED_OFFICIAL
        (
            farmers[1],
            "whatsapp",
            ComplaintCategory.PM_KISAN,
            UrgencyLevel.MEDIUM,
            ComplaintStatus.SUBMITTED_OFFICIAL,
            "CPG-2026-88412",
            {
                "farmer_name": farmers[1].name,
                "district": farmers[1].district,
                "taluka": farmers[1].taluka,
                "village": farmers[1].village,
                "problem_description": "ई-केवायसी पूर्ण होने के बावजूद 18वीं किस्त नहीं आई।",
                "registered": True,
                "pending_installment": "18",
            },
            False,
        ),
        # 4. IRRIGATION_WATER - HIGH - ACKNOWLEDGED_OFFICIAL
        (
            farmers[2],
            "web",
            ComplaintCategory.IRRIGATION_WATER,
            UrgencyLevel.HIGH,
            ComplaintStatus.ACKNOWLEDGED_OFFICIAL,
            "AAPL-WRD-2026-309",
            {
                "farmer_name": farmers[2].name,
                "district": farmers[2].district,
                "taluka": farmers[2].taluka,
                "village": farmers[2].village,
                "problem_description": "Pravara left canal tail-end dry for 18 days during flowering.",
                "water_source": "canal",
                "issue_type": "no water at tail end",
                "since_when": "18 days",
                "scheme_or_canal_name": "Pravara Left Canal",
            },
            True,
        ),
        # 5. CROP_DAMAGE_DISEASE - MEDIUM - UNDER_REVIEW
        (
            farmers[1],
            "whatsapp",
            ComplaintCategory.CROP_DAMAGE_DISEASE,
            UrgencyLevel.MEDIUM,
            ComplaintStatus.UNDER_REVIEW,
            "KRISHI-YVT-2026-119",
            {
                "farmer_name": farmers[1].name,
                "district": farmers[1].district,
                "taluka": farmers[1].taluka,
                "village": farmers[1].village,
                "problem_description": "कपास की फसल में गुलाबी सुंडी का प्रकोप फैल गया है।",
                "crop": "cotton",
                "damage_cause": "pest",
                "date_noticed": "2026-10-20",
                "insured": True,
            },
            True,
        ),
        # 6. PM_KISAN - LOW - RESOLVED
        (
            farmers[2],
            "whatsapp",
            ComplaintCategory.PM_KISAN,
            UrgencyLevel.LOW,
            ComplaintStatus.RESOLVED,
            "PMK-2026-50921",
            {
                "farmer_name": farmers[2].name,
                "district": farmers[2].district,
                "taluka": farmers[2].taluka,
                "village": farmers[2].village,
                "problem_description": "17th installment failed due to Aadhaar bank mapping.",
                "registered": True,
                "pending_installment": "17",
            },
            False,
        ),
        # 7. SEED_FERTILIZER - MEDIUM - REJECTED
        (
            farmers[1],
            "web",
            ComplaintCategory.SEED_FERTILIZER,
            UrgencyLevel.MEDIUM,
            ComplaintStatus.REJECTED,
            "DAO-NSK-2026-041",
            {
                "farmer_name": farmers[1].name,
                "district": farmers[1].district,
                "taluka": farmers[1].taluka,
                "village": farmers[1].village,
                "problem_description": "यूरिया की बोरी का वजन कम होने की शिकायत।",
                "product_name": "IFFCO Urea",
                "seller_shop": "Mahalaxmi Agro",
                "purchase_date": "2026-07-02",
            },
            False,
        ),
        # 8. CROP_INSURANCE - LOW - SUBMITTED_OFFICIAL
        (
            farmers[2],
            "voice",
            ComplaintCategory.CROP_INSURANCE,
            UrgencyLevel.LOW,
            ComplaintStatus.SUBMITTED_OFFICIAL,
            "PMFBY-AHM-2026-773",
            {
                "farmer_name": farmers[2].name,
                "district": farmers[2].district,
                "taluka": farmers[2].taluka,
                "village": farmers[2].village,
                "problem_description": "Onion post-harvest loss claim pending survey report.",
                "crop": "onion",
                "season": "rabi",
                "loss_date": "2026-04-08",
            },
            True,
        ),
    ]

    created_codes: list[str] = []
    for idx, (farmer, channel, cat, urgency, target_status, ref, slots, has_img) in enumerate(complaints_spec, start=1):
        convo = Conversation(
            farmer_id=farmer.id,
            channel=channel,
            lang=farmer.preferred_lang,
            stage="REGISTERED",
            category=cat.value,
            slots=slots,
        )
        db.add(convo)
        db.flush()

        db.add(Message(conversation_id=convo.id, role="farmer", content=slots["problem_description"]))
        db.add(Message(conversation_id=convo.id, role="assistant", content="तक्रार किसान साथीमध्ये नोंदवली आहे."))

        routing = get_routing(cat.value)
        complaint = create_complaint(
            db,
            farmer=farmer,
            conversation=convo,
            category=cat,
            slots=slots,
            description=slots["problem_description"],
            urgency=urgency,
            channels={
                "primary": routing.primary_channel.model_dump(),
                "secondary": [c.model_dump() for c in routing.secondary_channels],
            },
            scheme=routing.primary_channel.name,
            commit=False,
        )

        evidence_list: list[Evidence] = []
        if has_img:
            storage_key = f"evidence/demo/sample_{idx}.png"
            if upload_to_storage:
                try:
                    upload_bytes(storage_key, _SAMPLE_PNG_BYTES, "image/png")
                except Exception:
                    pass
            ev = Evidence(
                complaint_id=complaint.id,
                conversation_id=convo.id,
                kind="photo",
                storage_key=storage_key,
                mime="image/png",
                confirmed_by_farmer=True,
            )
            db.add(ev)
            db.flush()
            evidence_list.append(ev)

        finalize_complaint(
            complaint,
            lang=farmer.preferred_lang,
            farmer=farmer,
            evidence_items=evidence_list,
        )
        db.commit()
        db.refresh(complaint)
        _advance_to(db, complaint, target_status, admin_id=admin_id, official_ref=ref)
        created_codes.append(complaint.code)

    return {
        "skipped": False,
        "farmers": len(farmers),
        "complaints": len(created_codes),
        "codes": created_codes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Kisan Saathi demo data")
    parser.add_argument("--skip-storage", action="store_true", help="Skip uploading sample PNGs to MinIO/S3")
    args = parser.parse_args()

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        result = seed_demo_data(db, upload_to_storage=not args.skip_storage)
    print(f"Demo seed complete: {result}")


if __name__ == "__main__":
    main()
