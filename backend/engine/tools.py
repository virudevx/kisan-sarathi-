"""JSON Schema tool definitions exposed to the LLMProvider."""

from typing import Any

from app.models import ComplaintCategory, UrgencyLevel

CONVERSATION_TOOLS: list[dict[str, Any]] = [
    {
        "name": "classify_category",
        "description": (
            "Classify the farmer's grievance into one of the 5 supported categories "
            "and estimate urgency."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "enum": [c.value for c in ComplaintCategory],
                },
                "confidence": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                },
                "urgency_hint": {
                    "type": "string",
                    "enum": [u.value for u in UrgencyLevel],
                },
            },
            "required": ["category", "confidence", "urgency_hint"],
            "additionalProperties": False,
        },
    },
    {
        "name": "update_slots",
        "description": (
            "Record ONLY slot values that the farmer explicitly stated in their message. "
            "Use 'unknown' if the farmer says they do not know a detail."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "slots": {
                    "type": "object",
                    "additionalProperties": True,
                },
            },
            "required": ["slots"],
            "additionalProperties": False,
        },
    },
    {
        "name": "request_evidence",
        "description": (
            "Ask the farmer once (optionally) for supporting photo/receipt/document evidence."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["photo", "receipt", "pdf", "other"],
                },
                "reason": {
                    "type": "string",
                },
            },
            "required": ["kind", "reason"],
            "additionalProperties": False,
        },
    },
    {
        "name": "confirm_and_register",
        "description": (
            "Register the complaint in Kisan Saathi ONLY after reading back the summary "
            "and receiving an explicit yes from the farmer. Pass confirmed=false if the farmer declines."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "confirmed": {
                    "type": "boolean",
                },
            },
            "required": ["confirmed"],
            "additionalProperties": False,
        },
    },
    {
        "name": "lookup_complaint",
        "description": (
            "Look up real database status for a complaint by code (KS-YYYY-NNNNNN) or the farmer's latest complaint."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": ["string", "null"],
                },
                "latest": {
                    "type": "boolean",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "escalate",
        "description": (
            "Escalate the conversation to human support when distressed, repeated failures, or requested."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                },
            },
            "required": ["reason"],
            "additionalProperties": False,
        },
    },
]


def get_tool_schemas() -> list[dict[str, Any]]:
    """Return a copy of the conversation tool schemas."""
    return list(CONVERSATION_TOOLS)
