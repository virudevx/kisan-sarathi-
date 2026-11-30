"""Conversation stages and validated state transitions for the conversation engine."""

from enum import Enum


class ConversationStage(str, Enum):
    """Lifecycle stages for a single farmer conversation."""

    GREETING = "GREETING"
    UNDERSTAND = "UNDERSTAND"
    CATEGORY_FOLLOWUPS = "CATEGORY_FOLLOWUPS"
    EVIDENCE = "EVIDENCE"
    CONFIRM = "CONFIRM"
    REGISTERED = "REGISTERED"
    TRACKING = "TRACKING"


ALLOWED_STAGE_TRANSITIONS: dict[ConversationStage, set[ConversationStage]] = {
    ConversationStage.GREETING: {
        ConversationStage.UNDERSTAND,
        ConversationStage.CATEGORY_FOLLOWUPS,
        ConversationStage.TRACKING,
    },
    ConversationStage.UNDERSTAND: {
        ConversationStage.UNDERSTAND,
        ConversationStage.CATEGORY_FOLLOWUPS,
        ConversationStage.TRACKING,
    },
    ConversationStage.CATEGORY_FOLLOWUPS: {
        ConversationStage.CATEGORY_FOLLOWUPS,
        ConversationStage.UNDERSTAND,
        ConversationStage.EVIDENCE,
        ConversationStage.CONFIRM,
        ConversationStage.TRACKING,
    },
    ConversationStage.EVIDENCE: {
        ConversationStage.EVIDENCE,
        ConversationStage.CONFIRM,
        ConversationStage.CATEGORY_FOLLOWUPS,
        ConversationStage.TRACKING,
    },
    ConversationStage.CONFIRM: {
        ConversationStage.CONFIRM,
        ConversationStage.CATEGORY_FOLLOWUPS,
        ConversationStage.REGISTERED,
        ConversationStage.TRACKING,
    },
    ConversationStage.REGISTERED: {
        ConversationStage.REGISTERED,
        ConversationStage.TRACKING,
        ConversationStage.UNDERSTAND,
    },
    ConversationStage.TRACKING: {
        ConversationStage.TRACKING,
        ConversationStage.UNDERSTAND,
        ConversationStage.CATEGORY_FOLLOWUPS,
    },
}


class InvalidStageTransitionError(ValueError):
    """Raised when attempting an illegal conversation stage transition."""


def can_transition_stage(
    current: ConversationStage | str,
    target: ConversationStage | str,
) -> bool:
    """Return True if current -> target is an allowed conversation stage transition."""
    curr_enum = current if isinstance(current, ConversationStage) else ConversationStage(current)
    tgt_enum = target if isinstance(target, ConversationStage) else ConversationStage(target)
    return tgt_enum in ALLOWED_STAGE_TRANSITIONS[curr_enum]


def validate_stage_transition(
    current: ConversationStage | str,
    target: ConversationStage | str,
) -> ConversationStage:
    """Validate and return target ConversationStage, or raise InvalidStageTransitionError."""
    curr_enum = current if isinstance(current, ConversationStage) else ConversationStage(current)
    tgt_enum = target if isinstance(target, ConversationStage) else ConversationStage(target)
    if tgt_enum not in ALLOWED_STAGE_TRANSITIONS[curr_enum]:
        raise InvalidStageTransitionError(
            f"Illegal conversation stage transition: {curr_enum.value} -> {tgt_enum.value}"
        )
    return tgt_enum
