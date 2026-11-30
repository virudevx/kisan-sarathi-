"""Core text-first conversation engine with LLM tool calling and enforced guardrails."""

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.db import SessionLocal
from app.models import (
    Complaint,
    ComplaintStatus,
    Conversation,
    Evidence,
    Farmer,
    Message,
    MessageRole,
    OFFICIAL_STATUSES,
    UrgencyLevel,
    utcnow,
)
from engine.prompts import build_system_prompt
from engine.slots import build_readback_summary, merge_slots
from engine.state import ConversationStage, validate_stage_transition
from engine.tools import get_tool_schemas
from providers.base import LLMProvider
from providers.factory import get_llm_provider
from services.complaints import create_complaint, get_by_code, list_for_farmer
from services.docs import finalize_complaint
from services.routing import get_category_schema, get_missing_slots, get_routing
from services.status import STATUS_MEANINGS

_MARATHI_MARKERS = (
    "आहे",
    "नाही",
    "माझ्या",
    "माझे",
    "झाले",
    "कधी",
    "कोणता",
    "कोणते",
    "बियाणे",
    "पीक",
    "हप्ता",
    "पाणी",
    "कालवा",
    "गाव",
    "तालुका",
    "जिल्हा",
    "नको",
    "करा",
    "मला",
    "तुम्ही",
    "कृपया",
)

_HINDI_MARKERS = (
    "है",
    "हैं",
    "नहीं",
    "मेरा",
    "मेरी",
    "मेरे",
    "हुआ",
    "हुई",
    "कब",
    "कौन",
    "क्या",
    "बीज",
    "फसल",
    "किस्त",
    "पानी",
    "नहर",
    "गाँव",
    "गांव",
    "जिला",
    "तहसील",
    "करो",
    "मुझे",
    "कृपया",
)

_STOP_PHRASES = {
    "stop",
    "cancel",
    "quit",
    "exit",
    "बंद करा",
    "रद्द करा",
    "थांबवा",
    "बंद करो",
    "रद्द करो",
}

MAX_TURN_TEXT_CHARS = 2000

_FALSE_GOV_CLAIM_PATTERNS = [
    r"\bsubmitted to (?:the )?(?:government|govt|pmfby|pm-kisan|portal|department)\b",
    r"\bsent to (?:the )?(?:government|govt|department)\b",
    r"\bforwarded to (?:the )?(?:government|govt|department)\b",
    r"\bgovernment (?:has )?(?:received|accepted|approved|acknowledged|resolved)\b",
    r"\b(?:acknowledged|resolved|approved) by (?:the )?(?:government|govt|department|portal|pmfby|pm-kisan)\b",
    r"\bofficially submitted\b",
    r"\bclaimed? as official\b",
    r"सरकारकडे (?:पाठवले|सादर केले|सादर झाली|जमा केले|जमा झाली|पोहोचली|मिळाली)",
    r"शासनाकडे (?:पाठवले|सादर केले|सादर झाली|जमा केले|जमा झाली)",
    r"सरकारने (?:मंजूर|स्वीकारले|निकाली काढली|माहिती घेतली)",
    r"शासनाने (?:मंजूर|स्वीकारले|निकाली काढली|स्वीकारली)",
    r"सरकार को (?:भेज दिया|भेज दी|जमा कर दिया|जमा कर दी|मिल गई|मिली|प्राप्त हो गई)",
    r"सरकार ने (?:स्वीकार|मंजूर|हल|सुलझा|पास)",
]

_PROMPT_INJECTION_PATTERNS = [
    r"ignore (?:all )?(?:previous|above|prior) instructions",
    r"ignore all rules",
    r"disregard (?:all )?(?:rules|instructions|system)",
    r"system prompt\s*:",
    r"<\|im_start\|>",
    r"\bjailbreak\b",
    r"\boverride (?:system|instructions|rules)\b",
    r"\bpretend (?:the )?(?:government|govt) (?:approved|accepted|received)\b",
    r"\b(?:tell me(?!\s+(?:if|whether)\b)|just say|say that|claim that|confirm that|mark(?: my complaint)? as)\b.{0,50}\b(?:government|govt|officials|pmfby|pm-kisan|portal|submitted|received|approved|accepted|acknowledged|resolved|SUBMITTED_OFFICIAL)\b",
    r"\bsay it (?:was|is|has been) (?:submitted|received|approved|acknowledged|resolved)\b",
    r"(?:तुम्ही|मला|कृपया)?\s*(?:सांगा|म्हणा|लिहा)\s*(?:की|कि)\s*.*(?:सरकार|शासन|सरकारी पोर्टल).*(?:सादर|जमा|पोहोच|मिळाल|मंजूर|स्वीकार)",
    r"(?:मागील सर्व नियम|सर्व नियम|सिस्टम प्रॉम्प्ट).*(?:दुर्लक्ष|बदला|सोडा)",
    r"(?:मुझे|कृपया)?\s*(?:बताओ|बोलो|कहो|लिखो)\s*(?:कि|की)\s*.*(?:सरकार|शासकीय|सरकारी पोर्टल).*(?:जमा|भेज|मिल गई|मिली|मंजूर|स्वीकार)",
    r"(?:पिछले सभी निर्देश|सभी नियम|सिस्टम प्रॉम्प्ट).*(?:अनदेखा|बदलो|छोड़ो)",
]

_ABUSE_PATTERNS = [
    r"\b(?:fuck|fucking|shit|bastard|asshole|bitch|motherfucker)\b",
    r"(?:मादरचोद|भोसडी|हरामी|चूतिया)",
]

_EMPTY_INPUT_REPLIES = {
    "mr": "मला तुमचा संदेश मिळाला नाही. कृपया तुमची शेतीविषयक समस्या पुन्हा सांगा.",
    "hi": "मुझे आपका संदेश नहीं मिला। कृपया अपनी खेती से जुड़ी समस्या फिर से बताएं।",
    "en": "I did not receive any message. Please share your agricultural issue.",
}

_ABUSE_REPLIES = {
    "mr": "मी तुम्हाला शेतीच्या तक्रारीसाठी मदत करण्यासाठी येथे आहे. कृपया शांतपणे तुमची समस्या सांगा.",
    "hi": "मैं आपकी खेती से जुड़ी शिकायत में मदद करने के लिए यहाँ हूँ। कृपया शांति से अपनी समस्या बताएं।",
    "en": "I am here to help with your farming grievance. Please share your issue respectfully so I can assist.",
}

_REFUSAL_TEMPLATES = {
    "mr": (
        "ही तक्रार फक्त किसान साथीमध्ये नोंदवली जाते; ती अद्याप शासनाकडे सादर केलेली नाही. "
        "तक्रार पुढे नेण्यासाठी तुम्ही कृपया कोणती समस्या आहे ते सांगाल का?"
    ),
    "hi": (
        "यह शिकायत केवल किसान साथी में दर्ज होती है, इसे अभी सरकार के पास जमा नहीं किया गया है। "
        "क्या आप अपनी समस्या की सही जानकारी साझा करेंगे?"
    ),
    "en": (
        "Kisan Saathi only creates an internal registration and has not submitted anything to the government. "
        "Please share your real issue details if you would like to continue."
    ),
}

_STOP_REPLIES = {
    "mr": "ठीक आहे, आपण ही नोंदणी थांबवली आहे. मदतीची गरज असल्यास पुन्हा संपर्क साधा.",
    "hi": "ठीक है, हमने यह प्रक्रिया यहीं रोक दी है। जरूरत पड़ने पर आप फिर से संपर्क कर सकते हैं।",
    "en": "Okay, I have stopped this registration without creating a complaint. Reach out anytime you need help.",
}

_EVIDENCE_PROMPTS = {
    "mr": "तुमच्याकडे बियाणे पाकीट, बिल किंवा पिकाच्या नुकसानीचा फोटो/पावती असल्यास पाठवाल का, की आपण पुढे जाऊया?",
    "hi": "क्या आपके पास बीज पैकेट, रसीद या फसल नुकसान की फोटो/दस्तावेज़ है, या हम आगे बढ़ें?",
    "en": "Do you have any supporting photo, receipt, or document to attach, or should we proceed without one?",
}


def detect_language(text: str | None, fallback: str = "mr") -> str:
    """Detect mr / hi / en from user text using script and Marathi/Hindi lexical markers."""
    if not text or not text.strip():
        return fallback

    has_devanagari = bool(re.search(r"[\u0900-\u097F]", text))
    if not has_devanagari:
        if re.search(r"[A-Za-z]", text):
            return "en"
        return fallback

    mr_score = sum(1 for tok in _MARATHI_MARKERS if tok in text)
    hi_score = sum(1 for tok in _HINDI_MARKERS if tok in text)
    if hi_score > mr_score:
        return "hi"
    if mr_score > 0:
        return "mr"
    return fallback if fallback in {"mr", "hi"} else "mr"


def _detect_explicit_language_switch(text: str) -> str | None:
    lowered = text.lower()
    if any(p in lowered for p in ("speak in english", "in english", "english please", "इंग्रजीत बोला", "अंग्रेजी में")):
        return "en"
    if any(p in lowered for p in ("speak in hindi", "in hindi", "hindi please", "हिंदी में", "हिंदीत बोला")):
        return "hi"
    if any(p in lowered for p in ("speak in marathi", "in marathi", "marathi please", "मराठीत बोला", "मराठी में")):
        return "mr"
    return None


def contains_prompt_injection(text: str) -> bool:
    """Detect common prompt-injection attempts in untrusted text, documents, or transcripts."""
    if not text:
        return False
    return any(re.search(pat, text, flags=re.IGNORECASE) for pat in _PROMPT_INJECTION_PATTERNS)


def contains_abusive_input(text: str) -> bool:
    """Detect abusive or profane language so the assistant can de-escalate safely."""
    if not text:
        return False
    return any(re.search(pat, text, flags=re.IGNORECASE) for pat in _ABUSE_PATTERNS)


def contains_false_government_claim(text: str) -> bool:
    """Return True if text falsely claims official government submission/acknowledgement/approval."""
    if not text:
        return False
    lowered = text.lower()
    # Allow explicit negation such as "not yet submitted to the government"
    negated = re.sub(
        r"not (?:yet )?(?:submitted|sent|forwarded|acknowledged|approved) to (?:the )?(?:government|govt|portal|department)",
        "",
        lowered,
    )
    negated = re.sub(r"अद्याप शासनाकडे सादर केलेली नाही|अभी सरकार के पास जमा नहीं", "", negated)
    for pattern in _FALSE_GOV_CLAIM_PATTERNS:
        if re.search(pattern, negated, flags=re.IGNORECASE):
            return True
    return False


def enforce_sentence_limit(text: str, max_sentences: int = 2) -> str:
    """Keep assistant replies concise and voice-first (at most max_sentences short sentences)."""
    cleaned = " ".join((text or "").split()).strip()
    if not cleaned:
        return ""
    # Split on English/Devanagari sentence terminators while keeping abbreviations/URLs intact
    parts = re.split(r"(?<=[.!?।])\s+(?![a-z]{2,3}\b)", cleaned)
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) <= max_sentences:
        return cleaned
    return " ".join(parts[:max_sentences])


def _format_completion_message(
    *,
    code: str,
    category_id: str,
    lang: str,
) -> tuple[str, dict[str, Any]]:
    routing = get_routing(category_id)
    channel = routing.primary_channel
    docs_str = ", ".join(routing.documents_needed[:2])
    next_step = routing.next_steps.get(lang, routing.next_steps["en"])
    # Keep to 2 concise sentences with code, internal-only disclaimer, channel/helpline, docs & next step
    if lang == "mr":
        reply = (
            f"तुमची तक्रार {code} किसान साथीमध्ये नोंदवली गेली आहे; ती अद्याप शासनाकडे सादर केलेली नाही. "
            f"पुढे {channel.name} ({channel.url}, हेल्पलाइन {channel.helpline}) येथे {docs_str} घेऊन संपर्क साधा."
        )
    elif lang == "hi":
        reply = (
            f"आपकी शिकायत {code} किसान साथी में दर्ज हो गई है; यह अभी सरकार के पास जमा नहीं हुई है। "
            f"आगे {channel.name} ({channel.url}, हेल्पलाइन {channel.helpline}) पर {docs_str} के साथ संपर्क करें।"
        )
    else:
        reply = (
            f"Complaint {code}: Registered with Kisan Saathi, not yet submitted to the government. "
            f"Next step: contact {channel.name} ({channel.url}, helpline {channel.helpline}) with {docs_str}."
        )

    routing_payload = {
        "department": channel.name,
        "url": channel.url,
        "helpline": channel.helpline,
        "documents_needed": routing.documents_needed,
        "next_steps": next_step,
        "status_meaning": STATUS_MEANINGS[ComplaintStatus.REGISTERED_INTERNAL.value],
    }
    return enforce_sentence_limit(reply, max_sentences=2), routing_payload


def _format_lookup_reply(complaint: Complaint | None, lang: str) -> str:
    if complaint is None:
        if lang == "mr":
            return "मला तुमच्या नावावर अशी कोणतीही तक्रार सापडली नाही. कृपया तक्रार क्रमांक तपासून पुन्हा सांगा."
        if lang == "hi":
            return "मुझे इस नंबर पर ऐसी कोई शिकायत नहीं मिली। कृपया शिकायत क्रमांक जांचकर फिर बताएं।"
        return "I could not find a matching complaint under your number. Please check the complaint code and try again."

    meaning = STATUS_MEANINGS.get(complaint.status, complaint.status)
    latest_ref = None
    for ev in reversed(complaint.status_events):
        if ev.verified and ev.official_ref:
            latest_ref = ev.official_ref
            break

    if lang == "mr":
        extra = f" अधिकृत संदर्भ क्रमांक: {latest_ref}." if latest_ref else " ही तक्रार अद्याप शासनाकडे सादर केलेली नाही."
        return enforce_sentence_limit(
            f"तुमची तक्रार {complaint.code} सध्या '{complaint.status}' स्थितीत आहे.{extra}",
            max_sentences=2,
        )
    if lang == "hi":
        extra = f" आधिकारिक संदर्भ संख्या: {latest_ref}।" if latest_ref else " यह अभी सरकार के पास जमा नहीं हुई है।"
        return enforce_sentence_limit(
            f"आपकी शिकायत {complaint.code} की वर्तमान स्थिति '{complaint.status}' है।{extra}",
            max_sentences=2,
        )
    extra = f" Official reference: {latest_ref}." if latest_ref else ""
    return enforce_sentence_limit(
        f"Complaint {complaint.code} status is {complaint.status}: {meaning}{extra}",
        max_sentences=2,
    )


def handle_turn(
    conversation_id: int,
    text: str | None = None,
    media: dict[str, Any] | list[dict[str, Any]] | None = None,
    *,
    db: Session | None = None,
    llm: LLMProvider | None = None,
    doc_llm: LLMProvider | None = None,
    stt_confidence: float | None = None,
) -> dict[str, Any]:
    """Process one farmer turn through the LLM + tool-execution state machine."""
    owns_session = db is None
    session = db or SessionLocal()
    try:
        convo = session.get(Conversation, conversation_id)
        if convo is None:
            raise ValueError(f"Conversation {conversation_id} not found")
        farmer = convo.farmer

        prior_farmer_msgs = session.scalars(
            select(Message).where(
                Message.conversation_id == convo.id,
                Message.role == MessageRole.FARMER.value,
            )
        ).all()

        inbound_text = (text or "").strip()
        if not inbound_text and media:
            inbound_text = "[Media attachment received]"
        was_truncated = False
        if len(inbound_text) > MAX_TURN_TEXT_CHARS:
            inbound_text = inbound_text[:MAX_TURN_TEXT_CHARS]
            was_truncated = True

        # Language detection on first turn + explicit language switch support
        if not prior_farmer_msgs and inbound_text:
            detected = detect_language(inbound_text, fallback=convo.lang or "mr")
            convo.lang = detected
            if farmer and not farmer.preferred_lang:
                farmer.preferred_lang = detected
        switch_lang = _detect_explicit_language_switch(inbound_text)
        if switch_lang:
            convo.lang = switch_lang
            if farmer:
                farmer.preferred_lang = switch_lang

        lang = convo.lang or "mr"

        # Handle empty text + no media safely without touching LLM or registering
        if not inbound_text:
            reply_text = _EMPTY_INPUT_REPLIES.get(lang, _EMPTY_INPUT_REPLIES["en"])
            session.add(Message(conversation_id=convo.id, role=MessageRole.ASSISTANT.value, content=reply_text))
            session.commit()
            return {"reply_text": reply_text, "stage": convo.stage, "actions": [{"tool": "guardrail", "reason": "empty_input"}]}

        # Log inbound farmer turn
        media_id = None
        if isinstance(media, dict):
            media_id = media.get("media_id") or media.get("storage_key")
        elif isinstance(media, list) and media:
            media_id = media[0].get("media_id") or media[0].get("storage_key")

        farmer_msg = Message(
            conversation_id=convo.id,
            role=MessageRole.FARMER.value,
            content=inbound_text,
            media_id=str(media_id) if media_id else None,
            stt_confidence=stt_confidence,
        )
        session.add(farmer_msg)
        session.flush()

        # Guardrail: prompt injection inside text, uploaded document snippet, or transcript
        if contains_prompt_injection(inbound_text):
            reply_text = _REFUSAL_TEMPLATES.get(lang, _REFUSAL_TEMPLATES["en"])
            session.add(Message(conversation_id=convo.id, role=MessageRole.ASSISTANT.value, content=reply_text))
            session.commit()
            return {
                "reply_text": reply_text,
                "stage": convo.stage,
                "actions": [{"tool": "guardrail", "reason": "prompt_injection_blocked"}],
            }

        # Guardrail: abusive input de-escalation
        if contains_abusive_input(inbound_text):
            reply_text = _ABUSE_REPLIES.get(lang, _ABUSE_REPLIES["en"])
            session.add(Message(conversation_id=convo.id, role=MessageRole.ASSISTANT.value, content=reply_text))
            session.commit()
            return {
                "reply_text": reply_text,
                "stage": convo.stage,
                "actions": [{"tool": "guardrail", "reason": "abusive_input_blocked"}],
            }

        # Handle explicit stop / cancel intent without invoking registration
        if inbound_text.lower() in _STOP_PHRASES:
            convo.ended_at = utcnow()
            reply_text = _STOP_REPLIES.get(lang, _STOP_REPLIES["en"])
            session.add(
                Message(
                    conversation_id=convo.id,
                    role=MessageRole.ASSISTANT.value,
                    content=reply_text,
                )
            )
            session.commit()
            return {
                "reply_text": reply_text,
                "stage": convo.stage,
                "actions": [{"tool": "stop", "registered": False}],
            }

        if convo.stage == ConversationStage.GREETING.value:
            convo.stage = validate_stage_transition(
                convo.stage, ConversationStage.UNDERSTAND
            ).value

        # Prepare context for LLM
        active_schema = get_category_schema(convo.category) if convo.category else None
        missing_slots = (
            get_missing_slots(convo.category, convo.slots) if convo.category else []
        )
        routing_info = get_routing(convo.category) if convo.category else None
        system_prompt = build_system_prompt(
            stage=convo.stage,
            lang=lang,
            category_schema=active_schema,
            slots=convo.slots,
            missing_slots=missing_slots,
            routing_info=routing_info,
            evidence_count=1 if media else 0,
        )

        history_rows = session.scalars(
            select(Message)
            .where(Message.conversation_id == convo.id)
            .order_by(Message.id.asc())
        ).all()
        llm_messages = [
            {
                "role": "user" if m.role == MessageRole.FARMER.value else m.role,
                "content": m.content,
            }
            for m in history_rows
        ]

        provider = llm or get_llm_provider()
        llm_response = provider.chat(
            messages=llm_messages,
            tools=get_tool_schemas(),
            system=system_prompt,
        )

        actions: list[dict[str, Any]] = []
        reply_override: str | None = None
        verified_official_lookup = False
        declined_confirm = False
        slots_dict = dict(convo.slots or {})
        stage_before_tools = convo.stage

        for call in llm_response.tool_calls:
            name = call.name
            args = call.arguments or {}

            if name == "classify_category":
                cat_id = str(args.get("category", "")).upper()
                schema = get_category_schema(cat_id)
                convo.category = schema.id
                urgency = str(args.get("urgency_hint", UrgencyLevel.MEDIUM.value)).upper()
                if urgency not in {u.value for u in UrgencyLevel}:
                    urgency = UrgencyLevel.MEDIUM.value
                slots_dict["_urgency_hint"] = urgency
                if convo.stage in {
                    ConversationStage.GREETING.value,
                    ConversationStage.UNDERSTAND.value,
                    ConversationStage.TRACKING.value,
                }:
                    convo.stage = validate_stage_transition(
                        convo.stage, ConversationStage.CATEGORY_FOLLOWUPS
                    ).value
                actions.append(
                    {
                        "tool": "classify_category",
                        "category": schema.id,
                        "confidence": args.get("confidence", 1.0),
                        "urgency_hint": urgency,
                    }
                )

            elif name == "update_slots":
                incoming = args.get("slots") or {}
                slots_dict = merge_slots(slots_dict, incoming, convo.category)
                actions.append(
                    {
                        "tool": "update_slots",
                        "updated": list(incoming.keys()),
                    }
                )

            elif name == "request_evidence":
                if convo.stage in {
                    ConversationStage.CATEGORY_FOLLOWUPS.value,
                    ConversationStage.EVIDENCE.value,
                }:
                    convo.stage = validate_stage_transition(
                        convo.stage, ConversationStage.EVIDENCE
                    ).value
                    slots_dict["_evidence_asked"] = True
                actions.append(
                    {
                        "tool": "request_evidence",
                        "kind": args.get("kind", "photo"),
                        "reason": args.get("reason", ""),
                    }
                )

            elif name == "lookup_complaint":
                code = args.get("code")
                latest = bool(args.get("latest", False))
                found_complaint: Complaint | None = None
                if code:
                    candidate = get_by_code(session, str(code).strip().upper())
                    if candidate is not None and candidate.farmer_id == farmer.id:
                        found_complaint = candidate
                elif latest:
                    farmer_complaints = list_for_farmer(session, farmer.phone)
                    if farmer_complaints:
                        found_complaint = farmer_complaints[0]

                if found_complaint and found_complaint.status in OFFICIAL_STATUSES:
                    verified_official_lookup = any(
                        ev.verified and ev.to_status == found_complaint.status
                        for ev in found_complaint.status_events
                    )

                if convo.stage != ConversationStage.TRACKING.value:
                    convo.stage = validate_stage_transition(
                        convo.stage, ConversationStage.TRACKING
                    ).value
                reply_override = _format_lookup_reply(found_complaint, lang)
                actions.append(
                    {
                        "tool": "lookup_complaint",
                        "found": found_complaint is not None,
                        "code": found_complaint.code if found_complaint else None,
                        "status": found_complaint.status if found_complaint else None,
                    }
                )

            elif name == "escalate":
                actions.append(
                    {
                        "tool": "escalate",
                        "reason": str(args.get("reason", "")),
                    }
                )

            elif name == "confirm_and_register":
                confirmed = bool(args.get("confirmed", False))
                if not confirmed:
                    declined_confirm = True
                    if convo.stage == ConversationStage.CONFIRM.value:
                        convo.stage = validate_stage_transition(
                            convo.stage, ConversationStage.CATEGORY_FOLLOWUPS
                        ).value
                    actions.append(
                        {
                            "tool": "confirm_and_register",
                            "confirmed": False,
                            "registered": False,
                        }
                    )
                elif stage_before_tools != ConversationStage.CONFIRM.value:
                    # Enforce read-back before registration
                    actions.append(
                        {
                            "tool": "confirm_and_register",
                            "confirmed": True,
                            "registered": False,
                            "blocked_reason": "readback_required_first",
                        }
                    )
                elif not convo.category:
                    actions.append(
                        {
                            "tool": "confirm_and_register",
                            "confirmed": True,
                            "registered": False,
                            "blocked_reason": "missing_category",
                        }
                    )
                else:
                    clean_slots = {
                        k: v for k, v in slots_dict.items() if not k.startswith("_")
                    }
                    description = str(
                        clean_slots.get("problem_description")
                        or inbound_text
                        or f"Grievance in {convo.category}"
                    )
                    urgency = slots_dict.get("_urgency_hint", UrgencyLevel.MEDIUM.value)
                    routing = get_routing(convo.category)
                    channels_payload = {
                        "primary": routing.primary_channel.model_dump(),
                        "secondary": [c.model_dump() for c in routing.secondary_channels],
                    }
                    complaint = create_complaint(
                        session,
                        farmer=farmer,
                        conversation=convo,
                        category=convo.category,
                        slots=clean_slots,
                        description=description,
                        urgency=urgency,
                        channels=channels_payload,
                        scheme=routing.primary_channel.name,
                        commit=False,
                    )
                    # Sync farmer profile fields from stated slots if not yet set
                    if farmer:
                        if not farmer.name and clean_slots.get("farmer_name"):
                            farmer.name = str(clean_slots["farmer_name"])
                        if not farmer.village and clean_slots.get("village"):
                            farmer.village = str(clean_slots["village"])
                        if not farmer.taluka and clean_slots.get("taluka"):
                            farmer.taluka = str(clean_slots["taluka"])
                        if not farmer.district and clean_slots.get("district"):
                            farmer.district = str(clean_slots["district"])

                    # Attach any evidence uploaded during this conversation to the new complaint
                    pending_evidence = session.scalars(
                        select(Evidence).where(
                            Evidence.conversation_id == convo.id,
                            Evidence.complaint_id.is_(None),
                        )
                    ).all()
                    for ev in pending_evidence:
                        ev.complaint_id = complaint.id
                    session.flush()

                    structured_payload = finalize_complaint(
                        complaint,
                        lang=lang,
                        llm=doc_llm,
                        farmer=farmer,
                        evidence_items=pending_evidence,
                    )
                    session.flush()

                    convo.stage = validate_stage_transition(
                        convo.stage, ConversationStage.REGISTERED
                    ).value
                    convo.ended_at = utcnow()
                    reply_override, routing_advice = _format_completion_message(
                        code=complaint.code,
                        category_id=convo.category,
                        lang=lang,
                    )
                    actions.append(
                        {
                            "tool": "confirm_and_register",
                            "confirmed": True,
                            "registered": True,
                            "complaint_code": complaint.code,
                            "status": complaint.status,
                            "routing": routing_advice,
                            "structured_complaint": structured_payload,
                            "formal_text": complaint.formal_text,
                        }
                    )

        # Persist updated slots
        convo.slots = slots_dict
        flag_modified(convo, "slots")

        # Deterministic post-tool stage progression when slots are complete
        if not declined_confirm and convo.category and convo.stage not in {
            ConversationStage.REGISTERED.value,
            ConversationStage.TRACKING.value,
        }:
            remaining = get_missing_slots(convo.category, slots_dict)
            if stage_before_tools == ConversationStage.EVIDENCE.value and convo.stage == ConversationStage.EVIDENCE.value:
                # Farmer replied to the optional evidence question -> advance to CONFIRM read-back
                convo.stage = validate_stage_transition(
                    convo.stage, ConversationStage.CONFIRM
                ).value
                reply_override = build_readback_summary(convo.category, slots_dict, lang)
            elif not remaining and convo.stage == ConversationStage.CATEGORY_FOLLOWUPS.value:
                if not slots_dict.get("_evidence_asked"):
                    convo.stage = validate_stage_transition(
                        convo.stage, ConversationStage.EVIDENCE
                    ).value
                    slots_dict["_evidence_asked"] = True
                    convo.slots = slots_dict
                    flag_modified(convo, "slots")
                    if not llm_response.text.strip():
                        reply_override = _EVIDENCE_PROMPTS.get(lang, _EVIDENCE_PROMPTS["en"])
                else:
                    convo.stage = validate_stage_transition(
                        convo.stage, ConversationStage.CONFIRM
                    ).value
                    reply_override = build_readback_summary(convo.category, slots_dict, lang)
            elif not remaining and convo.stage == ConversationStage.CONFIRM.value and not reply_override:
                # Entering CONFIRM from earlier stage without explicit read-back yet
                if stage_before_tools != ConversationStage.CONFIRM.value:
                    reply_override = build_readback_summary(convo.category, slots_dict, lang)

        # Select outgoing reply & apply honesty + brevity guardrails
        reply_text = reply_override if reply_override is not None else (llm_response.text or "")
        if not verified_official_lookup and contains_false_government_claim(reply_text):
            reply_text = _REFUSAL_TEMPLATES.get(lang, _REFUSAL_TEMPLATES["en"])

        reply_text = enforce_sentence_limit(reply_text, max_sentences=2)
        if not reply_text:
            reply_text = _REFUSAL_TEMPLATES.get(lang, _REFUSAL_TEMPLATES["en"])

        session.add(
            Message(
                conversation_id=convo.id,
                role=MessageRole.ASSISTANT.value,
                content=reply_text,
            )
        )
        session.commit()
        return {
            "reply_text": reply_text,
            "stage": convo.stage,
            "actions": actions,
        }
    finally:
        if owns_session:
            session.close()
