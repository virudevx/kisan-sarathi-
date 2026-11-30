"""Initial schema: farmers, conversations, messages, complaints, evidence, status_events, notifications, admin_users.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-28 00:40:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OFFICIAL_STATUSES_SQL = (
    "'SUBMITTED_OFFICIAL', 'ACKNOWLEDGED_OFFICIAL', 'UNDER_REVIEW', 'RESOLVED', 'REJECTED'"
)


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "postgresql":
        op.execute(sa.schema.CreateSequence(sa.Sequence("complaint_code_seq", start=1, increment=1)))

    op.create_table(
        "complaint_sequences",
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("last_seq", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("year"),
    )

    op.create_table(
        "farmers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=True),
        sa.Column("preferred_lang", sa.String(length=8), nullable=False, server_default="mr"),
        sa.Column("village", sa.String(length=150), nullable=True),
        sa.Column("taluka", sa.String(length=150), nullable=True),
        sa.Column("district", sa.String(length=150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_farmers_phone", "farmers", ["phone"], unique=True)

    op.create_table(
        "admin_users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="admin"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_users_email", "admin_users", ["email"], unique=True)

    op.create_table(
        "conversations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("farmer_id", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("lang", sa.String(length=8), nullable=False, server_default="mr"),
        sa.Column("stage", sa.String(length=32), nullable=False, server_default="GREETING"),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column("slots", _json_type(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["farmer_id"], ["farmers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversations_farmer_id", "conversations", ["farmer_id"], unique=False)

    op.create_table(
        "messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=24), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("media_id", sa.String(length=255), nullable=True),
        sa.Column("stt_confidence", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"], unique=False)

    op.create_table(
        "complaints",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("farmer_id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("scheme", sa.String(length=128), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("formal_text", sa.Text(), nullable=True),
        sa.Column("slots", _json_type(), nullable=False),
        sa.Column("urgency", sa.String(length=16), nullable=False, server_default="MEDIUM"),
        sa.Column("recommended_channels", _json_type(), nullable=False),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default="REGISTERED_INTERNAL"
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ("
            "'REGISTERED_INTERNAL', 'READY_FOR_SUBMISSION', "
            "'SUBMITTED_OFFICIAL', 'ACKNOWLEDGED_OFFICIAL', "
            "'UNDER_REVIEW', 'RESOLVED', 'REJECTED'"
            ")",
            name="ck_complaints_valid_status",
        ),
        sa.CheckConstraint("urgency IN ('LOW', 'MEDIUM', 'HIGH')", name="ck_complaints_valid_urgency"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["farmer_id"], ["farmers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_complaints_code", "complaints", ["code"], unique=True)
    op.create_index("ix_complaints_farmer_id", "complaints", ["farmer_id"], unique=False)
    op.create_index("ix_complaints_conversation_id", "complaints", ["conversation_id"], unique=False)

    op.create_table(
        "evidence",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("complaint_id", sa.Integer(), nullable=True),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("mime", sa.String(length=128), nullable=False),
        sa.Column("extracted", _json_type(), nullable=False),
        sa.Column("confirmed_by_farmer", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["complaint_id"], ["complaints.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evidence_complaint_id", "evidence", ["complaint_id"], unique=False)
    op.create_index("ix_evidence_conversation_id", "evidence", ["conversation_id"], unique=False)

    op.create_table(
        "status_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("complaint_id", sa.Integer(), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=False),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("official_ref", sa.String(length=128), nullable=True),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(to_status NOT IN ("
            "'SUBMITTED_OFFICIAL', 'ACKNOWLEDGED_OFFICIAL', "
            "'UNDER_REVIEW', 'RESOLVED', 'REJECTED'"
            ")) OR ("
            "verified = true "
            "AND official_ref IS NOT NULL "
            "AND length(trim(official_ref)) > 0 "
            "AND actor LIKE 'admin:%'"
            ")",
            name="ck_status_events_official_requires_verified",
        ),
        sa.ForeignKeyConstraint(["complaint_id"], ["complaints.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_status_events_complaint_id", "status_events", ["complaint_id"], unique=False)

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("complaint_id", sa.Integer(), nullable=False),
        sa.Column("farmer_id", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("template", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["complaint_id"], ["complaints.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["farmer_id"], ["farmers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_complaint_id", "notifications", ["complaint_id"], unique=False)
    op.create_index("ix_notifications_farmer_id", "notifications", ["farmer_id"], unique=False)

    if dialect == "postgresql":
        op.execute(
            f"""
            CREATE OR REPLACE FUNCTION enforce_official_status_event()
            RETURNS TRIGGER AS $$
            BEGIN
                IF NEW.status IN ({_OFFICIAL_STATUSES_SQL}) THEN
                    IF NOT EXISTS (
                        SELECT 1 FROM status_events
                        WHERE complaint_id = NEW.id
                          AND to_status = NEW.status
                          AND verified = TRUE
                          AND official_ref IS NOT NULL
                          AND length(trim(official_ref)) > 0
                          AND actor LIKE 'admin:%'
                    ) THEN
                        RAISE EXCEPTION 'Official status % requires a verified admin status_event with official_ref', NEW.status;
                    END IF;
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;

            CREATE TRIGGER trg_complaints_official_status
            BEFORE INSERT OR UPDATE OF status ON complaints
            FOR EACH ROW EXECUTE FUNCTION enforce_official_status_event();
            """
        )
    elif dialect == "sqlite":
        op.execute(
            f"""
            CREATE TRIGGER IF NOT EXISTS trg_complaints_official_insert
            BEFORE INSERT ON complaints
            WHEN NEW.status IN ({_OFFICIAL_STATUSES_SQL})
            BEGIN
                SELECT RAISE(ABORT, 'Official status requires a verified admin status_event with official_ref')
                WHERE NOT EXISTS (
                    SELECT 1 FROM status_events
                    WHERE complaint_id = NEW.id
                      AND to_status = NEW.status
                      AND verified = 1
                      AND official_ref IS NOT NULL
                      AND length(trim(official_ref)) > 0
                      AND actor LIKE 'admin:%'
                );
            END;
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER IF NOT EXISTS trg_complaints_official_update
            BEFORE UPDATE OF status ON complaints
            WHEN NEW.status IN ({_OFFICIAL_STATUSES_SQL})
            BEGIN
                SELECT RAISE(ABORT, 'Official status requires a verified admin status_event with official_ref')
                WHERE NOT EXISTS (
                    SELECT 1 FROM status_events
                    WHERE complaint_id = NEW.id
                      AND to_status = NEW.status
                      AND verified = 1
                      AND official_ref IS NOT NULL
                      AND length(trim(official_ref)) > 0
                      AND actor LIKE 'admin:%'
                );
            END;
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_complaints_official_status ON complaints;")
        op.execute("DROP FUNCTION IF EXISTS enforce_official_status_event();")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_complaints_official_insert;")
        op.execute("DROP TRIGGER IF EXISTS trg_complaints_official_update;")

    op.drop_index("ix_notifications_farmer_id", table_name="notifications")
    op.drop_index("ix_notifications_complaint_id", table_name="notifications")
    op.drop_table("notifications")

    op.drop_index("ix_status_events_complaint_id", table_name="status_events")
    op.drop_table("status_events")

    op.drop_index("ix_evidence_conversation_id", table_name="evidence")
    op.drop_index("ix_evidence_complaint_id", table_name="evidence")
    op.drop_table("evidence")

    op.drop_index("ix_complaints_conversation_id", table_name="complaints")
    op.drop_index("ix_complaints_farmer_id", table_name="complaints")
    op.drop_index("ix_complaints_code", table_name="complaints")
    op.drop_table("complaints")

    op.drop_index("ix_messages_conversation_id", table_name="messages")
    op.drop_table("messages")

    op.drop_index("ix_conversations_farmer_id", table_name="conversations")
    op.drop_table("conversations")

    op.drop_index("ix_admin_users_email", table_name="admin_users")
    op.drop_table("admin_users")

    op.drop_index("ix_farmers_phone", table_name="farmers")
    op.drop_table("farmers")

    op.drop_table("complaint_sequences")

    if dialect == "postgresql":
        op.execute(sa.schema.DropSequence(sa.Sequence("complaint_code_seq")))
