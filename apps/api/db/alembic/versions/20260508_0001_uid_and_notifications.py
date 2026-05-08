"""align uid lengths and add notification dispatch table

Revision ID: 20260508_0001
Revises:
Create Date: 2026-05-08
"""

from alembic import op
import sqlalchemy as sa

revision = "20260508_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ALTER COLUMN id TYPE VARCHAR(128)")
    op.execute("ALTER TABLE appointments ALTER COLUMN user_id TYPE VARCHAR(128)")
    op.execute("ALTER TABLE medications ALTER COLUMN user_id TYPE VARCHAR(128)")
    op.execute("ALTER TABLE medication_logs ALTER COLUMN user_id TYPE VARCHAR(128)")
    op.execute("ALTER TABLE symptom_checks ALTER COLUMN user_id TYPE VARCHAR(128)")
    op.execute("ALTER TABLE chat_messages ALTER COLUMN user_id TYPE VARCHAR(128)")
    op.execute("ALTER TABLE device_tokens ALTER COLUMN user_id TYPE VARCHAR(128)")

    op.create_table(
        "notification_dispatches",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("dispatch_key", sa.String(length=220), nullable=False),
        sa.Column("user_id", sa.String(length=128), nullable=False),
        sa.Column("medication_id", sa.String(length=36), nullable=True),
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column("scheduled_for", sa.String(length=20), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PENDING", "SENT", "FAILED", "SKIPPED", name="notificationdispatchstatus"),
            nullable=False,
        ),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["medication_id"], ["medications.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dispatch_key"),
    )
    op.create_index(op.f("ix_notification_dispatches_dispatch_key"), "notification_dispatches", ["dispatch_key"], unique=False)
    op.create_index(op.f("ix_notification_dispatches_medication_id"), "notification_dispatches", ["medication_id"], unique=False)
    op.create_index(op.f("ix_notification_dispatches_scheduled_for"), "notification_dispatches", ["scheduled_for"], unique=False)
    op.create_index(op.f("ix_notification_dispatches_user_id"), "notification_dispatches", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_notification_dispatches_user_id"), table_name="notification_dispatches")
    op.drop_index(op.f("ix_notification_dispatches_scheduled_for"), table_name="notification_dispatches")
    op.drop_index(op.f("ix_notification_dispatches_medication_id"), table_name="notification_dispatches")
    op.drop_index(op.f("ix_notification_dispatches_dispatch_key"), table_name="notification_dispatches")
    op.drop_table("notification_dispatches")
