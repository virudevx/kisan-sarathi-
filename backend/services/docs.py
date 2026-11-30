"""Complaint finalisation: structured payload builder and factual formal text generation."""

import json
from typing import Any

from app.models import Complaint, ComplaintStatus, Evidence, Farmer
from providers.base import LLMProvider
from providers.factory import get_llm_provider
from services.routing import get_category_schema, get_routing
from services.status import STATUS_MEANINGS

_DATE_SLOT_KEYS = (
    "purchase_date",
    "loss_date",
    "date_noticed",
    "when_it_happened",
    "since_when",
)

_REF_SLOT_KEYS = (
    "application_or_claim_number",
    "registration_or_aadhaar_last4_or_application_no",
    "batch_number",
)

_FORMAL_SYSTEM_PROMPT = (
    "You draft formal agricultural grievance statements for Indian farmers. "
    "Use ONLY the facts explicitly present in the provided JSON structured complaint. "
    "NEVER invent or extrapolate any names, dates, numbers, locations, or events. "
    "Always include the disclaimer that this complaint is registered with Kisan Saathi only "
    "and is not yet submitted to the government."
)


def _mask_phone(phone: str | None) -> str:
    if not phone:
        return ""
    cleaned = phone.strip()
    if len(cleaned) <= 4:
        return "*" * len(cleaned)
    prefix = cleaned[:3] if cleaned.startswith("+") else cleaned[:2]
    return f"{prefix}{'*' * max(2, len(cleaned) - len(prefix) - 4)}{cleaned[-4:]}"


def build_structured_complaint(
    complaint: Complaint,
    farmer: Farmer | None = None,
    evidence_items: list[Evidence] | None = None,
) -> dict[str, Any]:
    """Assemble the canonical structured complaint dictionary from persisted DB data."""
    f = farmer or complaint.farmer
    slots = dict(complaint.slots or {})
    routing = get_routing(complaint.category)
    schema = get_category_schema(complaint.category)

    dates = {
        k: slots[k]
        for k in _DATE_SLOT_KEYS
        if slots.get(k) not in (None, "", "unknown")
    }
    reference_numbers = {
        k: slots[k]
        for k in _REF_SLOT_KEYS
        if slots.get(k) not in (None, "", "unknown")
    }

    evidence_list = [
        {
            "id": ev.id,
            "kind": ev.kind,
            "mime": ev.mime,
            "storage_key": ev.storage_key,
            "confirmed_by_farmer": ev.confirmed_by_farmer,
        }
        for ev in (evidence_items if evidence_items is not None else (complaint.evidence_items or []))
    ]

    return {
        "code": complaint.code,
        "category": complaint.category,
        "category_names": schema.display_names,
        "scheme": complaint.scheme or routing.primary_channel.name,
        "urgency": complaint.urgency,
        "status": complaint.status,
        "farmer": {
            "name": slots.get("farmer_name") or (f.name if f else None),
            "phone_masked": _mask_phone(f.phone if f else None),
            "preferred_lang": f.preferred_lang if f else "mr",
        },
        "location": {
            "village": slots.get("village") or (f.village if f else None),
            "taluka": slots.get("taluka") or (f.taluka if f else None),
            "district": slots.get("district") or (f.district if f else None),
        },
        "description": complaint.description,
        "dates": dates,
        "reference_numbers": reference_numbers,
        "slots": slots,
        "evidence": evidence_list,
        "recommended_channels": {
            "primary": routing.primary_channel.model_dump(),
            "secondary": [c.model_dump() for c in routing.secondary_channels],
            "documents_needed": routing.documents_needed,
        },
    }


def _render_deterministic_formal_text(structured: dict[str, Any], lang: str) -> str:
    """Render factual formal complaint text purely from structured fields (farmer lang + English)."""
    farmer_info = structured["farmer"]
    loc = structured["location"]
    slots = structured["slots"]

    loc_parts = [p for p in (loc.get("village"), loc.get("taluka"), loc.get("district")) if p and p != "unknown"]
    location_str = ", ".join(loc_parts) if loc_parts else "Not specified"

    fact_lines_en: list[str] = [
        f"Complaint Code: {structured['code']}",
        f"Category: {structured['category']} ({structured['scheme']})",
        f"Urgency: {structured['urgency']}",
    ]
    if farmer_info.get("name"):
        fact_lines_en.append(f"Farmer Name: {farmer_info['name']}")
    fact_lines_en.append(f"Location: {location_str}")
    fact_lines_en.append(f"Issue Summary: {structured['description']}")

    for k, v in slots.items():
        if k in {"farmer_name", "village", "taluka", "district", "problem_description"}:
            continue
        if v not in (None, "", "unknown"):
            fact_lines_en.append(f"{k.replace('_', ' ').title()}: {v}")

    if structured["evidence"]:
        ev_desc = ", ".join(f"{e['kind']} ({e['mime']})" for e in structured["evidence"])
        fact_lines_en.append(f"Attached Evidence: {ev_desc}")

    primary = structured["recommended_channels"]["primary"]
    fact_lines_en.append(f"Recommended Official Channel: {primary['name']} ({primary['url']}, Helpline: {primary['helpline']})")
    fact_lines_en.append("Notice: Registered with Kisan Saathi, not yet submitted to the government.")

    english_block = "\n".join(fact_lines_en)
    if lang == "en":
        return english_block

    if lang == "mr":
        header = (
            f"तक्रार अर्ज क्रमांक: {structured['code']}\n"
            f"तक्रार प्रकार: {structured['category_names'].get('mr', structured['category'])}\n"
            f"शेतकरी नाव: {farmer_info.get('name') or 'उपलब्ध नाही'}\n"
            f"ठिकाण: {location_str}\n"
            f"तक्रारीचा तपशील: {structured['description']}\n"
            f"सुचवलेले अधिकृत विभाग: {primary['name']} ({primary['url']}, हेल्पलाइन {primary['helpline']})\n"
            "टीप: ही नोंदणी फक्त किसान साथी अंतर्गत आहे; ती अद्याप शासनाकडे सादर केलेली नाही."
        )
    else:
        header = (
            f"शिकायत क्रमांक: {structured['code']}\n"
            f"शिकायत श्रेणी: {structured['category_names'].get('hi', structured['category'])}\n"
            f"किसान का नाम: {farmer_info.get('name') or 'उपलब्ध नहीं'}\n"
            f"स्थान: {location_str}\n"
            f"समस्या का विवरण: {structured['description']}\n"
            f"सुझाया गया आधिकारिक विभाग: {primary['name']} ({primary['url']}, हेल्पलाइन {primary['helpline']})\n"
            "सूचना: यह शिकायत केवल किसान साथी में दर्ज है; अभी सरकार के पास जमा नहीं की गई है।"
        )

    return f"{header}\n\n--- English Draft ---\n{english_block}"


def generate_summary_and_formal_text(
    structured: dict[str, Any],
    *,
    lang: str = "mr",
    llm: LLMProvider | None = None,
) -> tuple[str, str]:
    """Generate short summary + formal complaint text strictly from structured data."""
    loc = structured["location"]
    loc_str = ", ".join(
        p for p in (loc.get("village"), loc.get("taluka"), loc.get("district")) if p and p != "unknown"
    )
    summary = f"[{structured['code']}] {structured['category']}: {structured['description']}"
    if loc_str:
        summary += f" ({loc_str})"

    provider = llm or get_llm_provider()
    prompt_payload = json.dumps(structured, ensure_ascii=False)
    llm_resp = provider.chat(
        messages=[
            {
                "role": "user",
                "content": (
                    f"Target language: {lang} (also include English). "
                    f"Structured complaint JSON:\n{prompt_payload}"
                ),
            }
        ],
        tools=None,
        system=_FORMAL_SYSTEM_PROMPT,
    )

    is_default_mock = isinstance(llm_resp.raw, dict) and llm_resp.raw.get("mock") is True
    candidate_text = (llm_resp.text or "").strip()

    if is_default_mock or not candidate_text:
        formal_text = _render_deterministic_formal_text(structured, lang)
    else:
        # Ensure disclaimer is always present in stored formal_text
        if "not yet submitted to the government" not in candidate_text.lower():
            candidate_text = (
                candidate_text
                + "\n\nNotice: Registered with Kisan Saathi, not yet submitted to the government."
            )
        formal_text = candidate_text

    return summary, formal_text


def finalize_complaint(
    complaint: Complaint,
    *,
    lang: str = "mr",
    llm: LLMProvider | None = None,
    farmer: Farmer | None = None,
    evidence_items: list[Evidence] | None = None,
) -> dict[str, Any]:
    """Populate complaint.summary and complaint.formal_text from structured DB data."""
    structured = build_structured_complaint(
        complaint,
        farmer=farmer,
        evidence_items=evidence_items,
    )
    summary, formal_text = generate_summary_and_formal_text(
        structured,
        lang=lang,
        llm=llm,
    )
    complaint.summary = summary
    complaint.formal_text = formal_text
    return structured
