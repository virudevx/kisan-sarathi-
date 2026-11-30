"""Slot merging, normalization, and read-back summary helpers."""

from typing import Any

from services.routing import get_category_schema


def merge_slots(
    existing: dict[str, Any] | None,
    updates: dict[str, Any] | None,
    category_id: str | None = None,
) -> dict[str, Any]:
    """Merge newly extracted slot values into existing slots without dropping prior answers.

    Only non-None, non-empty values overwrite existing slots. If category_id is given,
    known schema keys are preserved and extra internal keys (like _urgency_hint) are retained.
    """
    merged = dict(existing or {})
    if not updates:
        return merged

    allowed_keys: set[str] | None = None
    if category_id:
        schema = get_category_schema(category_id)
        allowed_keys = {s.key for s in schema.required_slots + schema.optional_slots}

    for key, val in updates.items():
        if val is None:
            continue
        if isinstance(val, str):
            stripped = val.strip()
            if not stripped:
                continue
            val = stripped
        if allowed_keys is not None and not key.startswith("_") and key not in allowed_keys:
            # Keep farmer-stated extra info only if it's a common slot or valid schema field;
            # ignore arbitrary hallucinated keys outside schema.
            continue
        merged[key] = val

    return merged


def build_readback_summary(
    category_id: str,
    slots: dict[str, Any],
    lang: str = "mr",
) -> str:
    """Build a concise read-back confirmation prompt in the farmer's language."""
    schema = get_category_schema(category_id)
    cat_name = schema.display_names.get(lang, schema.display_names["en"])

    parts: list[str] = []
    for key in ("farmer_name", "village", "district", "crop", "product_name", "pending_installment", "water_source"):
        val = slots.get(key)
        if val and str(val).lower() != "unknown":
            parts.append(str(val))
    detail_snippet = ", ".join(parts[:4]) if parts else cat_name

    if lang == "mr":
        return f"तुमची {cat_name} तक्रार ({detail_snippet}) किसान साथीमध्ये नोंदवू का? कृपया हो किंवा नाही सांगा."
    if lang == "hi":
        return f"क्या मैं आपकी {cat_name} शिकायत ({detail_snippet}) किसान साथी में दर्ज करूँ? कृपया हाँ या नहीं बताएं।"
    return f"Shall I register your {cat_name} complaint ({detail_snippet}) with Kisan Saathi? Please say yes or no."
