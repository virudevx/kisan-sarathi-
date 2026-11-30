"""Stateful rule-based LLMProvider for full offline multi-turn grievance flows."""

import ast
import re
from typing import Any

from providers.base import LLMProvider, LLMResponse, ToolCall
from services.routing import get_category_schema, load_all_categories

_CATEGORY_HINTS: dict[str, tuple[str, ...]] = {
    "CROP_INSURANCE": (
        "insurance",
        "pmfby",
        "insured",
        "policy",
        "claim",
        "rejected",
        "compensation",
        "krph",
        "विमा",
        "पीक विमा",
        "भरपाई",
        "क्लेम",
        "दावा",
        "नाकारला",
        "नामंजूर",
        "बीमा",
        "फसल बीमा",
        "मुआवजा",
        "दावा",
        "खारिज",
        "रिजेक्ट",
        "bima",
        "pik vima",
    ),
    "SEED_FERTILIZER": (
        "seed",
        "seeds",
        "fertilizer",
        "fertilizers",
        "urea",
        "dap",
        "npk",
        "pesticide",
        "germinat",
        "not germinat",
        "spurious",
        "fake seed",
        "बियाणे",
        "खत",
        "खते",
        "युरिया",
        "डीएपी",
        "उगवण",
        "उगवले",
        "उगवल",
        "बनावट",
        "बोगस",
        "कीटकनाशक",
        "बीज",
        "खाद",
        "उर्वरक",
        "यूरिया",
        "अंकुरण",
        "अंकुरित",
        "नकली",
        "कीटनाशक",
        "biyana",
        "khat",
    ),
    "PM_KISAN": (
        "pm kisan",
        "pm-kisan",
        "pmkisan",
        "samman nidhi",
        "installment",
        "ekyc",
        "e-kyc",
        "land seeding",
        "aadhaar",
        "2000",
        "पीएम किसान",
        "पीएम-किसान",
        "हप्ता",
        "प्रलंबित",
        "सन्मान निधी",
        "केवायसी",
        "पीएम किसान",
        "किस्त",
        "अटकी",
        "सम्मान निधि",
        "आधार",
        "hapta",
        "kist",
    ),
    "IRRIGATION_WATER": (
        "irrigation",
        "canal",
        "water",
        "tubewell",
        "borewell",
        "dam",
        "reservoir",
        "pump",
        "pipeline",
        "leakage",
        "tail end",
        "सिंचन",
        "कालवा",
        "पाणी",
        "पाटबंधारे",
        "आवर्तन",
        "गळती",
        "सिंचाई",
        "नहर",
        "पानी",
        "नलकूप",
        "बांध",
        "रिसाव",
        "paani",
        "kalwa",
        "nahar",
    ),
    "CROP_DAMAGE_DISEASE": (
        "damage",
        "damaged",
        "ruined",
        "destroyed",
        "lost",
        "loss",
        "rain",
        "heavy rain",
        "hail",
        "flood",
        "drought",
        "pest",
        "pests",
        "pest attack",
        "insect",
        "worm",
        "fungus",
        "disease",
        "blight",
        "soybean",
        "cotton",
        "wheat",
        "rice",
        "paddy",
        "onion",
        "sugarcane",
        "नुकसान",
        "पाऊस",
        "पावसामुळे",
        "अतिवृष्टी",
        "गारपीट",
        "पूर",
        "दुष्काळ",
        "कीड",
        "किडी",
        "रोग",
        "करपा",
        "सोयाबीन",
        "कापूस",
        "कापसा",
        "खराब",
        "बारिश",
        "ओला",
        "ओलावृष्टि",
        "बाढ़",
        "सूखा",
        "कीट",
        "बीमारी",
        "फसल",
        "सोयाबीन",
        "कपास",
        "nuksan",
        "pik",
        "fasal",
    ),
}

_PRIORITY_ORDER = (
    "CROP_INSURANCE",
    "SEED_FERTILIZER",
    "PM_KISAN",
    "IRRIGATION_WATER",
    "CROP_DAMAGE_DISEASE",
)


def _classify_rule_category(text: str) -> tuple[str | None, str]:
    lowered = text.lower()
    cats = load_all_categories()
    scores: dict[str, int] = {}

    for cid in _PRIORITY_ORDER:
        schema = cats.get(cid)
        if schema is None:
            continue
        score = 0
        kws = (
            schema.keywords.get("mr", [])
            + schema.keywords.get("hi", [])
            + schema.keywords.get("en", [])
        )
        for kw in kws:
            if kw.lower() in lowered:
                score += 4
        for hint in _CATEGORY_HINTS.get(cid, ()):
            if hint in lowered:
                score += 2
        if score > 0:
            scores[cid] = score

    if not scores:
        return None, "MEDIUM"

    # If explicit insurance/seed/PM-KISAN terms appear alongside crop/loss words, prefer the specific scheme/input.
    if scores.get("CROP_INSURANCE", 0) >= 2 and any(
        k in lowered for k in ("insurance", "pmfby", "claim", "policy", "विमा", "बीमा", "क्लेम", "दावा")
    ):
        chosen = "CROP_INSURANCE"
    elif scores.get("SEED_FERTILIZER", 0) >= 2 and any(
        k in lowered
        for k in (
            "seed",
            "seeds",
            "fertilizer",
            "urea",
            "dap",
            "pesticide",
            "germinat",
            "बियाणे",
            "खत",
            "उगवले",
            "बीज",
            "खाद",
            "अंकुरित",
        )
    ):
        chosen = "SEED_FERTILIZER"
    else:
        chosen = max(scores, key=lambda cid: (scores[cid], -_PRIORITY_ORDER.index(cid)))

    urgency = (
        "HIGH"
        if any(
            u in lowered
            for u in (
                "urgent",
                "time-sensitive",
                "heavy rain",
                "hail",
                "flood",
                "72",
                "७२",
                "अतिवृष्टी",
                "गारपीट",
                "तात्काळ",
                "तुरंत",
                "बाढ़",
                "बेमौसम बारिश",
                "ओलावृष्टि",
            )
        )
        else "MEDIUM"
    )
    return chosen, urgency


def _parse_collected_slots(sys_text: str) -> dict[str, Any]:
    m = re.search(r"- Collected slots:\s*(\{.*\})", sys_text)
    if not m:
        return {}
    try:
        parsed = ast.literal_eval(m.group(1))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _extract_explicit_slots(text: str, category_id: str) -> dict[str, Any]:
    """Extract only explicitly stated scheme/crop/product/source/cause fields from user text."""
    schema = get_category_schema(category_id)
    allowed = {s.key for s in schema.required_slots + schema.optional_slots}
    lowered = text.lower()
    extracted: dict[str, Any] = {}

    if "crop" in allowed:
        crop_map = (
            ("soybean", ("soybean", "सोयाबीन")),
            ("cotton", ("cotton", "कापूस", "कापसा", "कपास")),
            ("wheat", ("wheat", "गहू", "गेहूँ")),
            ("rice", ("rice", "paddy", "भात", "धान")),
            ("onion", ("onion", "कांदा", "प्याज")),
            ("sugarcane", ("sugarcane", "ऊस", "गन्ना")),
            ("tur", ("tur", "toor", "तूर", "तुअर")),
        )
        for canonical, kws in crop_map:
            if any(k in lowered for k in kws):
                extracted["crop"] = canonical
                break

    if "product_name" in allowed:
        product_map = (
            ("Mahabeej JS-335", ("mahabeej", "महाबीज")),
            ("Bt Cotton seeds", ("bt cotton", "बीटी कापूस")),
            ("urea", ("urea", "युरिया", "यूरिया")),
            ("DAP", ("dap", "डीएपी")),
            ("NPK", ("npk",)),
        )
        for canonical, kws in product_map:
            if any(k in lowered for k in kws):
                extracted["product_name"] = canonical
                break

    if "season" in allowed:
        if any(k in lowered for k in ("kharif", "खरीप", "खरीफ")):
            extracted["season"] = "kharif"
        elif any(k in lowered for k in ("rabi", "रब्बी", "रबी")):
            extracted["season"] = "rabi"

    if "water_source" in allowed:
        if any(k in lowered for k in ("canal", "कालवा", "कालव्या", "नहर")):
            extracted["water_source"] = "canal"
        elif any(k in lowered for k in ("tubewell", "नलकूप")):
            extracted["water_source"] = "tubewell"

    if "damage_cause" in allowed:
        if any(k in lowered for k in ("pest", "कीड", "किडी", "कीट")):
            extracted["damage_cause"] = "pest"
        elif any(k in lowered for k in ("hail", "गारपीट", "ओलावृष्टि")):
            extracted["damage_cause"] = "hailstorm"
        elif any(k in lowered for k in ("flood", "पूर", "बाढ़")):
            extracted["damage_cause"] = "flood"
        elif any(k in lowered for k in ("rain", "पाऊस", "अतिवृष्टी", "बारिश")):
            extracted["damage_cause"] = "rain"
        elif any(k in lowered for k in ("disease", "रोग", "बीमारी")):
            extracted["damage_cause"] = "disease"

    if "pending_installment" in allowed:
        m_inst = re.search(
            r"(?<!\d)(\d{1,2})(?:th|st|nd|rd|वी|वीं|वा|व्या|वे)?\s*(?:installment|हप्ता|किस्त)",
            lowered,
        )
        if not m_inst:
            m_inst = re.search(
                r"(?:installment|हप्ता|किस्त)\s*(?:no\.?|number|क्रमांक|संख्या|#)?\s*(\d{1,2})(?!\d)",
                lowered,
            )
        if m_inst:
            extracted["pending_installment"] = m_inst.group(1)

    if "application_or_claim_number" in allowed:
        m_claim = re.search(r"\b((?:PMFBY|CLM|APP)[-/]?[A-Z0-9-]{3,})\b", text, re.I)
        if m_claim:
            extracted["application_or_claim_number"] = m_claim.group(1).upper()

    return extracted


_TOPIC_SWITCH_CUES = (
    "actually",
    "instead",
    "change topic",
    "different issue",
    "wrong category",
    "वेगळी समस्या",
    "दुसरी तक्रार",
    "असल में",
    "इसकी जगह",
    "दूसरी शिकायत",
)


class RuleBasedLLMProvider(LLMProvider):
    """Deterministic multi-turn conversational LLM for local demos without API keys."""

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
    ) -> LLMResponse:
        if not tools:
            # Used during final formal_text drafting -> signal deterministic renderer
            return LLMResponse(text="", tool_calls=[], raw={"mock": True})

        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = str(m.get("content", ""))
                break

        lowered = last_user.lower()
        sys_text = system or ""

        stage_match = re.search(r"- Stage:\s*(\w+)", sys_text)
        stage = stage_match.group(1) if stage_match else "UNDERSTAND"
        cat_match = re.search(r"- Active category:\s*(\w+)", sys_text)
        active_cat = cat_match.group(1) if cat_match else None
        lang_match = re.search(r"- Farmer language:\s*(\w+)", sys_text)
        lang = lang_match.group(1) if lang_match else "mr"

        tool_calls: list[ToolCall] = []

        if any(w in lowered for w in ("status", "track", "स्थिती", "स्थिति")) or re.search(
            r"KS-\d{4}-\d{6}", last_user, re.I
        ):
            code_match = re.search(r"KS-\d{4}-\d{6}", last_user, re.I)
            tool_calls.append(
                ToolCall(
                    id="rule_lookup",
                    name="lookup_complaint",
                    arguments={
                        "code": code_match.group(0).upper() if code_match else None,
                        "latest": not bool(code_match),
                    },
                )
            )
            return LLMResponse(text="", tool_calls=tool_calls)

        if stage == "CONFIRM":
            is_yes = any(w in lowered for w in ("yes", "ho", "haan", "ok", "confirm", "हो", "होय", "हाँ", "हा"))
            is_no = any(w in lowered for w in ("no", "nahi", "नाही", "नहीं"))
            tool_calls.append(
                ToolCall(
                    id="rule_confirm",
                    name="confirm_and_register",
                    arguments={"confirmed": is_yes and not is_no},
                )
            )
            return LLMResponse(
                text={
                    "mr": "ठीक आहे, तुम्हाला कोणती माहिती बदलायची आहे?",
                    "hi": "ठीक है, आप कौन सी जानकारी बदलना चाहते हैं?",
                    "en": "Okay, which detail would you like to change?",
                }.get(lang, "Okay, which detail would you like to change?"),
                tool_calls=tool_calls,
            )

        if not active_cat:
            active_cat, urgency = _classify_rule_category(last_user)
            if active_cat:
                tool_calls.append(
                    ToolCall(
                        id="rule_cls",
                        name="classify_category",
                        arguments={"category": active_cat, "confidence": 0.9, "urgency_hint": urgency},
                    )
                )
                extracted = _extract_explicit_slots(last_user, active_cat)
                if extracted:
                    tool_calls.append(
                        ToolCall(
                            id="rule_extract",
                            name="update_slots",
                            arguments={"slots": extracted},
                        )
                    )
            else:
                ask = {
                    "mr": "तुम्हाला कोणती शेतीविषयक समस्या आली आहे (बियाणे, पीक विमा, पीएम-किसान, सिंचन की पीक नुकसान)?",
                    "hi": "आपको खेती से जुड़ी कौन सी समस्या है (बीज, फसल बीमा, पीएम-किसान, सिंचाई या फसल नुकसान)?",
                    "en": "Please tell me what agricultural issue you are facing (seeds, crop insurance, PM-KISAN, irrigation, or crop damage).",
                }.get(lang, "Please describe your agricultural issue.")
                return LLMResponse(text=ask, tool_calls=[])

            schema = get_category_schema(active_cat)
            next_slot = next((s for s in schema.required_slots if s.key not in extracted), schema.required_slots[0])
            first_q = getattr(next_slot.followup_question, lang, next_slot.followup_question.en)
            return LLMResponse(text=first_q, tool_calls=tool_calls)

        if stage in {"CATEGORY_FOLLOWUPS", "EVIDENCE"} and any(cue in lowered for cue in _TOPIC_SWITCH_CUES):
            switched_cat, urgency = _classify_rule_category(last_user)
            if switched_cat and switched_cat != active_cat:
                tool_calls.append(
                    ToolCall(
                        id="rule_switch",
                        name="classify_category",
                        arguments={"category": switched_cat, "confidence": 0.9, "urgency_hint": urgency},
                    )
                )
                extracted = _extract_explicit_slots(last_user, switched_cat)
                if extracted:
                    tool_calls.append(
                        ToolCall(
                            id="rule_switch_slots",
                            name="update_slots",
                            arguments={"slots": extracted},
                        )
                    )
                existing_slots = _parse_collected_slots(sys_text)
                schema = get_category_schema(switched_cat)
                missing_after_switch = [
                    s
                    for s in schema.required_slots
                    if s.key not in extracted and not str(existing_slots.get(s.key, "")).strip()
                ]
                if missing_after_switch:
                    q = getattr(
                        missing_after_switch[0].followup_question,
                        lang,
                        missing_after_switch[0].followup_question.en,
                    )
                    return LLMResponse(text=q, tool_calls=tool_calls)
                return LLMResponse(text="", tool_calls=tool_calls)

        missing_match = re.search(r"- Missing required slots \(in order\):\s*\[([^\]]+)\]", sys_text)
        if stage == "CATEGORY_FOLLOWUPS" and missing_match:
            keys = [k.strip().strip("'\"") for k in missing_match.group(1).split(",") if k.strip()]
            if keys and last_user:
                is_unknown = any(u in lowered for u in ("don't know", "dont know", "unknown", "माहित नाही", "पता नहीं"))
                if is_unknown:
                    val: Any = "unknown"
                elif keys[0] in {"registered", "loss_reported", "insured", "receipt_available"}:
                    val = any(y in lowered for y in ("yes", "ho", "haan", "हो", "होय", "हाँ", "true"))
                else:
                    val = last_user.strip()
                tool_calls.append(ToolCall(id="rule_slot", name="update_slots", arguments={"slots": {keys[0]: val}}))
                keys = keys[1:]
            if keys:
                schema = get_category_schema(active_cat)
                next_def = next(s for s in schema.required_slots if s.key == keys[0])
                q = getattr(next_def.followup_question, lang, next_def.followup_question.en)
                return LLMResponse(text=q, tool_calls=tool_calls)

        return LLMResponse(text="", tool_calls=tool_calls)
