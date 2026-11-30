"""Routing knowledge base and category schema loaders with Pydantic validation."""

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
import yaml

from app.config import settings


class FollowupQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mr: str
    hi: str
    en: str


class SlotDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    type: str
    followup_question: FollowupQuestion
    evidence_hint: str | None = None
    extraction_hint: str | None = None


class CategorySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    display_names: dict[str, str]
    keywords: dict[str, list[str]]
    required_slots: list[SlotDefinition]
    optional_slots: list[SlotDefinition] = Field(default_factory=list)


class ChannelInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    url: str
    helpline: str
    verify: bool = False


class RoutingInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: str
    primary_channel: ChannelInfo
    secondary_channels: list[ChannelInfo] = Field(default_factory=list)
    documents_needed: list[str] = Field(default_factory=list)
    next_steps: dict[str, str]
    last_verified: str


def _resolve_config_dir() -> Path:
    raw = Path(settings.CONFIG_DIR)
    if raw.is_absolute() and raw.exists():
        return raw

    # Check relative to backend directory or workspace root
    candidates = [
        raw,
        Path(__file__).resolve().parents[2] / "config",
        Path(__file__).resolve().parents[1] / "config",
    ]
    for candidate in candidates:
        if candidate.exists() and (candidate / "categories").exists():
            return candidate.resolve()

    return (Path(__file__).resolve().parents[2] / "config").resolve()


@lru_cache
def load_all_categories() -> dict[str, CategorySchema]:
    """Load and validate all category YAML definitions."""
    config_dir = _resolve_config_dir()
    categories_dir = config_dir / "categories"
    if not categories_dir.exists():
        raise FileNotFoundError(f"Categories directory not found at: {categories_dir}")

    categories: dict[str, CategorySchema] = {}
    for yaml_file in sorted(categories_dir.glob("*.yaml")):
        with open(yaml_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        schema = CategorySchema.model_validate(data)
        categories[schema.id] = schema

    return categories


def get_category_schema(category_id: str) -> CategorySchema:
    """Return the validated schema for a specific category id."""
    cats = load_all_categories()
    normalized = category_id.upper()
    if normalized not in cats:
        raise KeyError(f"Category '{category_id}' not found. Available: {list(cats.keys())}")
    return cats[normalized]


@lru_cache
def load_routing_kb() -> dict[str, RoutingInfo]:
    """Load and validate the routing knowledge base YAML."""
    config_dir = _resolve_config_dir()
    routing_file = config_dir / "routing.yaml"
    if not routing_file.exists():
        raise FileNotFoundError(f"Routing KB file not found at: {routing_file}")

    with open(routing_file, "r", encoding="utf-8") as f:
        raw_data = yaml.safe_load(f)

    routing_kb: dict[str, RoutingInfo] = {}
    for cat_key, info in raw_data.items():
        routing_obj = RoutingInfo.model_validate(info)
        routing_kb[cat_key.upper()] = routing_obj

    return routing_kb


def get_routing(category_id: str) -> RoutingInfo:
    """Fetch routing channels and next steps for a given category."""
    kb = load_routing_kb()
    normalized = category_id.upper()
    if normalized not in kb:
        raise KeyError(f"Routing not found for category '{category_id}'. Available: {list(kb.keys())}")
    return kb[normalized]


def get_missing_slots(
    category_id: str,
    current_slots: dict[str, Any] | None,
) -> list[SlotDefinition]:
    """Return list of required slots that are currently empty or None, in stable priority order.

    A slot is considered filled if present in current_slots with a non-empty string,
    non-None boolean, or non-None number. If the user stated 'unknown' or slot has a value,
    it is not considered missing.
    """
    schema = get_category_schema(category_id)
    slots = current_slots or {}

    missing: list[SlotDefinition] = []
    for slot_def in schema.required_slots:
        val = slots.get(slot_def.key)
        # Check if missing / empty
        if val is None:
            missing.append(slot_def)
        elif isinstance(val, str) and not val.strip():
            missing.append(slot_def)

    return missing
