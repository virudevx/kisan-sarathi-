"""Pydantic schemas for Kisan Saathi domain models."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models import ComplaintCategory, ComplaintStatus, UrgencyLevel


class FarmerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    phone: str
    name: str | None = None
    preferred_lang: str
    village: str | None = None
    taluka: str | None = None
    district: str | None = None
    created_at: datetime


class StatusEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    complaint_id: int
    from_status: str | None = None
    to_status: str
    actor: str
    note: str | None = None
    official_ref: str | None = None
    verified: bool
    created_at: datetime


class ComplaintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    farmer_id: int
    conversation_id: int | None = None
    category: ComplaintCategory | str
    scheme: str | None = None
    description: str
    summary: str | None = None
    formal_text: str | None = None
    slots: dict[str, Any] = Field(default_factory=dict)
    urgency: UrgencyLevel | str
    recommended_channels: dict[str, Any] = Field(default_factory=dict)
    status: ComplaintStatus | str
    created_at: datetime
    updated_at: datetime
