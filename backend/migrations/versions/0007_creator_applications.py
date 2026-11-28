"""creator applications: the sign-up form on the site, approved or rejected in the panel
(spec 0008)

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-28 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "creator_applications",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("bio", sa.Text(), nullable=False),
        sa.Column("pastor_name", sa.String(length=200), nullable=False),
        sa.Column("special_data_consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("birth_date", sa.Date(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("accuracy_confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("review_note", sa.String(length=1000), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name=op.f("ck_creator_applications_status_valid"),
        ),
        sa.CheckConstraint(
            "display_name !~ '^[[:space:]\\u00a0]*$'",
            name=op.f("ck_creator_applications_display_name_not_blank"),
        ),
        sa.CheckConstraint(
            "email = lower(email)", name=op.f("ck_creator_applications_email_lower")
        ),
        sa.CheckConstraint(
            "pastor_name = '' OR special_data_consent_at IS NOT NULL",
            name=op.f("ck_creator_applications_pastor_name_needs_consent"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by_user_id"],
            ["users.id"],
            name=op.f("fk_creator_applications_decided_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_creator_applications_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_creator_applications")),
    )
    op.create_index(
        op.f("ix_creator_applications_email"), "creator_applications", ["email"], unique=False
    )
    op.create_index(
        op.f("ix_creator_applications_status"), "creator_applications", ["status"], unique=False
    )
    op.create_index(
        "uq_creator_applications_pending_email",
        "creator_applications",
        ["email"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index("uq_creator_applications_pending_email", table_name="creator_applications")
    op.drop_index(op.f("ix_creator_applications_status"), table_name="creator_applications")
    op.drop_index(op.f("ix_creator_applications_email"), table_name="creator_applications")
    op.drop_table("creator_applications")
