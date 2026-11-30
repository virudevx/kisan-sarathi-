"""Interactive CLI text simulator for Kisan Saathi conversation engine."""

import argparse
from pathlib import Path
import re
import sys

# Ensure backend/ is on sys.path when invoked from repo root or scripts/
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Conversation, Farmer
from engine.conversation import detect_language, handle_turn
from providers.base import LLMProvider, LLMResponse, ToolCall
from services.routing import get_missing_slots, load_all_categories


class RuleBasedDemoLLM(LLMProvider):
    """Offline rule-based LLM simulator that drives full conversations across all 5 categories."""

    def chat(self, messages, tools=None, system=None) -> LLMResponse:
        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = str(m.get("content", ""))
                break
        lowered = last_user.lower()
        sys_text = system or ""

        # Determine current stage and active category from system prompt
        stage_match = re.search(r"- Stage:\s*(\w+)", sys_text)
        stage = stage_match.group(1) if stage_match else "UNDERSTAND"
        cat_match = re.search(r"- Active category:\s*(\w+)", sys_text)
        active_cat = cat_match.group(1) if cat_match else None
        lang_match = re.search(r"- Farmer language:\s*(\w+)", sys_text)
        lang = lang_match.group(1) if lang_match else detect_language(last_user)

        tool_calls: list[ToolCall] = []

        if "status" in lowered or "track" in lowered or "स्थिती" in last_user or "स्थिति" in last_user:
            code_match = re.search(r"KS-\d{4}-\d{6}", last_user, re.IGNORECASE)
            tool_calls.append(
                ToolCall(
                    id="sim_lookup",
                    name="lookup_complaint",
                    arguments={"code": code_match.group(0).upper() if code_match else None, "latest": not bool(code_match)},
                )
            )
            return LLMResponse(text="", tool_calls=tool_calls)

        if stage == "CONFIRM":
            is_yes = any(w in lowered for w in ("yes", "ho", "haan", "ok", "confirm", "हो", "होय", "हाँ", "हा"))
            is_no = any(w in lowered for w in ("no", "nahi", "नाही", "नहीं"))
            tool_calls.append(
                ToolCall(id="sim_confirm", name="confirm_and_register", arguments={"confirmed": is_yes and not is_no})
            )
            return LLMResponse(text="कृपया कोणता बदल हवा आहे ते सांगा." if not is_yes else "", tool_calls=tool_calls)

        # Classify category if not yet classified
        if not active_cat:
            cats = load_all_categories()
            best_cat = None
            for cid, schema in cats.items():
                kws = schema.keywords.get("mr", []) + schema.keywords.get("hi", []) + schema.keywords.get("en", [])
                if any(kw.lower() in lowered for kw in kws):
                    best_cat = cid
                    break
            if best_cat:
                active_cat = best_cat
                tool_calls.append(
                    ToolCall(
                        id="sim_cls",
                        name="classify_category",
                        arguments={"category": best_cat, "confidence": 0.9, "urgency_hint": "MEDIUM"},
                    )
                )
            else:
                q = {
                    "mr": "तुम्हाला नेमकी कोणती शेतीविषयक समस्या आली आहे (बियाणे, पीक विमा, पीएम-किसान, पाणी की पीक नुकसान)?",
                    "hi": "आपको खेती से जुड़ी कौन सी समस्या है (बीज, फसल बीमा, पीएम-किसान, सिंचाई या फसल नुकसान)?",
                    "en": "Could you tell me what agricultural issue you are facing (seeds, insurance, PM-KISAN, water, or crop damage)?",
                }[lang]
                return LLMResponse(text=q, tool_calls=[])

        # Fill next missing slot if we are in CATEGORY_FOLLOWUPS
        missing = get_missing_slots(active_cat, {})
        missing_match = re.search(r"- Missing required slots \(in order\):\s*\[([^\]]+)\]", sys_text)
        if stage == "CATEGORY_FOLLOWUPS" and missing_match:
            keys = [k.strip().strip("'\"") for k in missing_match.group(1).split(",") if k.strip()]
            if keys and last_user:
                val: object = "unknown" if any(u in lowered for u in ("don't know", "dont know", "माहित नाही", "पता नहीं")) else last_user
                if keys[0] in {"registered", "loss_reported", "insured", "receipt_available"}:
                    val = any(y in lowered for y in ("yes", "हो", "हाँ", "true"))
                tool_calls.append(ToolCall(id="sim_slot", name="update_slots", arguments={"slots": {keys[0]: val}}))
                keys = keys[1:]
            if keys:
                from services.routing import get_category_schema
                schema = get_category_schema(active_cat)
                next_def = next(s for s in schema.required_slots if s.key == keys[0])
                q = getattr(next_def.followup_question, lang, next_def.followup_question.en)
                return LLMResponse(text=q, tool_calls=tool_calls)

        if missing and stage in {"GREETING", "UNDERSTAND"}:
            q = getattr(missing[0].followup_question, lang, missing[0].followup_question.en)
            return LLMResponse(text=q, tool_calls=tool_calls)

        return LLMResponse(text="धन्यवाद.", tool_calls=tool_calls)


def run_cli(phone: str, db_path: str) -> None:
    engine = create_engine(f"sqlite:///{db_path}", future=True)

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    SessionFactory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    with SessionFactory() as db:
        farmer = db.query(Farmer).filter_by(phone=phone).first()
        if not farmer:
            farmer = Farmer(phone=phone, preferred_lang="mr")
            db.add(farmer)
            db.flush()
        convo = Conversation(farmer_id=farmer.id, channel="web", lang="mr", stage="GREETING")
        db.add(convo)
        db.commit()
        convo_id = convo.id

    llm = RuleBasedDemoLLM()
    print(f"Kisan Saathi Simulator started (conversation_id={convo_id}). Type 'quit' to exit.")
    while True:
        try:
            user_input = input("\nFarmer> ").strip()
        except EOFError:
            break
        if user_input.lower() in {"quit", "exit"}:
            break
        if not user_input:
            continue
        with SessionFactory() as db:
            result = handle_turn(convo_id, user_input, db=db, llm=llm)
        print(f"Kisan Saathi [{result['stage']}]> {result['reply_text']}")
        if result["actions"]:
            print(f"  actions: {result['actions']}")
        if result["stage"] == "REGISTERED":
            print("Conversation complete!")
            break


def main() -> None:
    parser = argparse.ArgumentParser(description="Kisan Saathi CLI text chat simulator")
    parser.add_argument("--phone", default="+919800000001", help="Simulated farmer phone number")
    parser.add_argument("--db", default="simulate_chat.db", help="SQLite DB file path")
    args = parser.parse_args()
    run_cli(args.phone, args.db)


if __name__ == "__main__":
    main()
