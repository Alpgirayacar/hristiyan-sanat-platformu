"""a published hymn always has its audio file

Hymns published without audio (demo data written straight into the database) go back to draft
first, so the check can be added.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-28 20:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RULE = "status <> 'published' OR kind <> 'hymn' OR audio_file_id IS NOT NULL"


def upgrade() -> None:
    op.execute(
        "UPDATE articles SET status = 'draft'"
        " WHERE status = 'published' AND kind = 'hymn' AND audio_file_id IS NULL"
    )
    op.create_check_constraint(op.f("ck_articles_published_hymn_has_audio"), "articles", RULE)


def downgrade() -> None:
    op.drop_constraint(op.f("ck_articles_published_hymn_has_audio"), "articles", type_="check")
