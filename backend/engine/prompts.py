"""Prompt loading and context assembly for the conversation engine."""

from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import settings
from services.routing import CategorySchema, RoutingInfo, SlotDefinition


@lru_cache
def load_base_system_prompt() -> str:
    """Load config/prompts/system.md from disk."""
    raw = Path(settings.CONFIG_DIR)
    candidates = [
        raw / "prompts" / "system.md",
        Path(__file__).resolve().parents[2] / "config" / "prompts" / "system.md",
        Path(__file__).resolve().parents[1] / "config" / "prompts" / "system.md",
    ]
    for path in candidates:
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
    raise FileNotFoundError("Could not locate config/prompts/system.md")


def build_system_prompt(
    *,
    stage: str,
    lang: str,
    category_schema: CategorySchema | None = None,
    slots: dict[str, Any] | None = None,
    missing_slots: list[SlotDefinition] | None = None,
    routing_info: RoutingInfo | None = None,
    evidence_count: int = 0,
) -> str:
    """Assemble the full system prompt with live state, active schema, and missing slots."""
    base = load_base_system_prompt()
    lines = [
        base,
        "",
        "## Current Conversation State",
        f"- Stage: {stage}",
        f"- Farmer language: {lang}",
        f"- Evidence files attached: {evidence_count}",
        f"- Collected slots: {slots or {}}",
    ]
    if category_schema is not None:
        lines.append(f"- Active category: {category_schema.id}")
        if missing_slots:
            next_slot = missing_slots[0]
            q_hint = getattr(next_slot.followup_question, lang, next_slot.followup_question.en)
            lines.append(f"- Missing required slots (in order): {[s.key for s in missing_slots]}")
            lines.append(f"- Next question hint ({lang}): {q_hint}")
        else:
            lines.append("- All required slots are collected.")
    if routing_info is not None:
        lines.append(
            f"- Official routing: {routing_info.primary_channel.name} "
            f"(URL: {routing_info.primary_channel.url}, Helpline: {routing_info.primary_channel.helpline})"
        )
    return "\n".join(lines)
