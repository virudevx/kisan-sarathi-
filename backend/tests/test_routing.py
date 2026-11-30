"""Tests for category schemas, routing KB, multilingual follow-ups, and missing slot calculation."""

import pytest

from services.routing import (
    CategorySchema,
    RoutingInfo,
    get_category_schema,
    get_missing_slots,
    get_routing,
    load_all_categories,
    load_routing_kb,
)

EXPECTED_CATEGORIES = {
    "SEED_FERTILIZER",
    "CROP_INSURANCE",
    "PM_KISAN",
    "IRRIGATION_WATER",
    "CROP_DAMAGE_DISEASE",
}

EXPECTED_LANGUAGES = {"mr", "hi", "en"}


def test_all_five_categories_load_and_validate():
    cats = load_all_categories()
    assert set(cats.keys()) == EXPECTED_CATEGORIES

    for cat_id, schema in cats.items():
        assert isinstance(schema, CategorySchema)
        assert schema.id == cat_id
        # Display names exist in all 3 languages
        assert set(schema.display_names.keys()) == EXPECTED_LANGUAGES
        for lang in EXPECTED_LANGUAGES:
            assert len(schema.display_names[lang].strip()) > 0
            assert lang in schema.keywords
            assert len(schema.keywords[lang]) >= 3


def test_questions_exist_in_all_three_languages_for_every_slot():
    cats = load_all_categories()
    for cat_id, schema in cats.items():
        all_slots = schema.required_slots + schema.optional_slots
        assert len(all_slots) > 0, f"No slots found for {cat_id}"

        for slot in all_slots:
            assert slot.key
            assert slot.type in {"string", "boolean", "integer", "number"}
            q = slot.followup_question
            for lang in EXPECTED_LANGUAGES:
                text = getattr(q, lang)
                assert isinstance(text, str), f"Missing {lang} question for slot {slot.key} in {cat_id}"
                assert len(text.strip()) > 5, f"Question too short for {slot.key} in {cat_id} ({lang})"


def test_missing_slot_calculation_and_stable_order():
    category = "SEED_FERTILIZER"
    schema = get_category_schema(category)
    required_keys = [s.key for s in schema.required_slots]

    # When no slots provided, all required slots returned in exact declaration order
    missing = get_missing_slots(category, {})
    assert [s.key for s in missing] == required_keys

    # Partially filled slots
    partially_filled = {
        "farmer_name": "Tukaram Shinde",
        "district": "Beed",
        "taluka": "",  # empty string should count as missing
    }
    missing_partial = get_missing_slots(category, partially_filled)
    missing_keys = [s.key for s in missing_partial]
    assert "farmer_name" not in missing_keys
    assert "district" not in missing_keys
    assert "taluka" in missing_keys
    assert "village" in missing_keys
    assert "product_name" in missing_keys

    # When all required slots are filled, missing is empty
    all_filled = {k: "dummy_value" for k in required_keys}
    assert len(get_missing_slots(category, all_filled)) == 0


def test_routing_kb_loads_and_validates():
    kb = load_routing_kb()
    assert set(kb.keys()) == EXPECTED_CATEGORIES

    for cat_id in EXPECTED_CATEGORIES:
        routing = get_routing(cat_id)
        assert isinstance(routing, RoutingInfo)
        assert routing.category_id == cat_id
        assert routing.primary_channel.name
        assert routing.primary_channel.url.startswith("https://")
        assert routing.primary_channel.helpline
        assert len(routing.documents_needed) >= 2
        for lang in EXPECTED_LANGUAGES:
            assert lang in routing.next_steps
            assert len(routing.next_steps[lang].strip()) > 20
        assert routing.last_verified


def test_invalid_category_raises_key_error():
    with pytest.raises(KeyError, match="not found"):
        get_category_schema("NON_EXISTENT_CATEGORY")

    with pytest.raises(KeyError, match="not found"):
        get_routing("NON_EXISTENT_CATEGORY")


def test_category_question_sets_differ_across_all_five_categories_and_cover_p1_05_slots():
    cats = load_all_categories()
    domain_slots: dict[str, set[str]] = {}

    for cid, schema in cats.items():
        all_keys = {s.key for s in schema.required_slots + schema.optional_slots}
        domain_slots[cid] = all_keys - {"farmer_name", "district", "taluka", "village", "problem_description", "when_it_happened"}

    # Pairwise distinct domain question sets across all 5 categories
    cat_ids = sorted(cats.keys())
    for i, c1 in enumerate(cat_ids):
        for c2 in cat_ids[i + 1 :]:
            assert domain_slots[c1] != domain_slots[c2], f"{c1} and {c2} share identical slot sets"

    # Specific P1-05 required/optional slot assertions
    assert {"product_name", "company", "purchase_date", "problem_after_sowing", "receipt_available"} <= domain_slots["SEED_FERTILIZER"]
    assert {"registered", "previous_installments_received", "pending_installment", "registration_or_aadhaar_last4_or_application_no"} <= domain_slots["PM_KISAN"]
    assert {"crop", "season", "loss_date", "loss_reported", "application_or_claim_number"} <= domain_slots["CROP_INSURANCE"]
    assert {"water_source", "issue_type", "since_when"} <= domain_slots["IRRIGATION_WATER"]
    assert {"crop", "damage_cause", "date_noticed"} <= domain_slots["CROP_DAMAGE_DISEASE"]

