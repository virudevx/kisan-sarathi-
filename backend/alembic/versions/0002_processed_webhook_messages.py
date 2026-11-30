"""Add processed_webhook_messages table for WhatsApp idempotency.

Revision ID: 0002_processed_webhook_messages
Revises: 0001_initial_schema
Create Date: 2026-11-28 00:56:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_processed_webhook_messages"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "processed_webhook_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("provider", sa.String(length=24), nullable=False, server_default="meta"),
        sa.Column("message_id", sa.String(length=128), nullable=False),
        sa.Column("farmer_phone", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_processed_webhook_messages_message_id",
        "processed_webhook_messages",
        ["message_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_processed_webhook_messages_message_id", table_name="processed_webhook_messages")
    op.drop_table("processed_webhook_messages")
