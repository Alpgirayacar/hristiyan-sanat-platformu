"""file uploader: stored_files.uploaded_by_user_id (spec 0006)

A creator may link only their own uploads to a work, so every stored file remembers the user who
uploaded it. Existing rows are filled from the uploader's address where that user still exists.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-28 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("stored_files", sa.Column("uploaded_by_user_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_stored_files_uploaded_by_user_id_users"),
        "stored_files",
        "users",
        ["uploaded_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    stored_files = sa.table(
        "stored_files",
        sa.column("uploaded_by", sa.String()),
        sa.column("uploaded_by_user_id", sa.BigInteger()),
    )
    users = sa.table("users", sa.column("id", sa.BigInteger()), sa.column("email", sa.String()))
    op.execute(
        stored_files.update()
        .where(sa.func.lower(stored_files.c.uploaded_by) == users.c.email)
        .values(uploaded_by_user_id=users.c.id)
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_stored_files_uploaded_by_user_id_users"), "stored_files", type_="foreignkey"
    )
    op.drop_column("stored_files", "uploaded_by_user_id")
