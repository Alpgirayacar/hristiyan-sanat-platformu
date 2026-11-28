"""writer sign-up details: pastor name, birth date, city (private) and the explicit consent the
pastor name needs (KVKK art. 6)

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-28 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "authors",
        sa.Column("pastor_name", sa.String(length=200), server_default="", nullable=False),
    )
    op.add_column("authors", sa.Column("birth_date", sa.Date(), nullable=True))
    op.add_column(
        "authors", sa.Column("city", sa.String(length=100), server_default="", nullable=False)
    )
    op.add_column(
        "authors",
        sa.Column("special_data_consent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.alter_column("authors", "pastor_name", server_default=None)
    op.alter_column("authors", "city", server_default=None)
    op.create_check_constraint(
        op.f("ck_authors_pastor_name_needs_consent"),
        "authors",
        "pastor_name = '' OR special_data_consent_at IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_authors_pastor_name_needs_consent"), "authors", type_="check")
    for column in ("special_data_consent_at", "city", "birth_date", "pastor_name"):
        op.drop_column("authors", column)
