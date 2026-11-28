"""members, creators and social: users table, work kinds and moderation, creator fields, likes,
saves, follows, comments, reports, notifications

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = "role IN ('superadmin', 'admin', 'editor', 'creator', 'member')"
OLD_ROLES = "role IN ('superadmin', 'admin', 'editor')"
WORK_STATUSES = "status IN ('draft', 'pending', 'published', 'rejected')"
OLD_WORK_STATUSES = "status IN ('draft', 'published')"
WORK_KINDS = (
    "kind IN ('article', 'prose', 'poem', 'prayer', 'story', 'testimony', 'cartoon', 'artwork',"
    " 'hymn')"
)
CREATOR_FIELDS = "field IN ('writer', 'poet', 'storyteller', 'musician', 'illustrator', 'witness')"


def _created_at() -> sa.Column[sa.DateTime]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    # --- admin_users -> users: everyone who signs in, with member and creator roles ---
    op.rename_table("admin_users", "users")
    op.execute("ALTER TABLE users RENAME CONSTRAINT pk_admin_users TO pk_users")
    op.execute("ALTER TABLE users RENAME CONSTRAINT uq_admin_users_email TO uq_users_email")
    op.execute(
        "ALTER TABLE users RENAME CONSTRAINT ck_admin_users_email_lower TO ck_users_email_lower"
    )
    op.drop_constraint(op.f("ck_admin_users_role_valid"), "users", type_="check")
    op.create_check_constraint(op.f("ck_users_role_valid"), "users", ROLES)
    op.execute(
        "ALTER TABLE auth_sessions RENAME CONSTRAINT fk_auth_sessions_user_id_admin_users"
        " TO fk_auth_sessions_user_id_users"
    )
    op.add_column("users", sa.Column("google_sub", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("apple_sub", sa.String(length=255), nullable=True))
    op.create_unique_constraint(op.f("uq_users_google_sub"), "users", ["google_sub"])
    op.create_unique_constraint(op.f("uq_users_apple_sub"), "users", ["apple_sub"])

    # --- authors = creator profiles ---
    op.add_column("authors", sa.Column("user_id", sa.BigInteger(), nullable=True))
    op.add_column(
        "authors", sa.Column("headline", sa.String(length=200), server_default="", nullable=False)
    )
    op.add_column(
        "authors", sa.Column("is_trusted", sa.Boolean(), server_default="false", nullable=False)
    )
    op.add_column(
        "authors", sa.Column("is_featured", sa.Boolean(), server_default="false", nullable=False)
    )
    op.create_foreign_key(
        op.f("fk_authors_user_id_users"),
        "authors",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(op.f("uq_authors_user_id"), "authors", ["user_id"])
    for column in ("headline", "is_trusted", "is_featured"):
        op.alter_column("authors", column, server_default=None)

    op.create_table(
        "creator_fields",
        sa.Column("author_id", sa.BigInteger(), nullable=False),
        sa.Column("field", sa.String(length=30), nullable=False),
        sa.CheckConstraint(CREATOR_FIELDS, name=op.f("ck_creator_fields_field_valid")),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["authors.id"],
            name=op.f("fk_creator_fields_author_id_authors"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("author_id", "field", name=op.f("pk_creator_fields")),
    )

    # --- articles = works: kind, owner, moderation, counters ---
    op.add_column(
        "articles",
        sa.Column("kind", sa.String(length=30), server_default="article", nullable=False),
    )
    op.add_column("articles", sa.Column("owner_user_id", sa.BigInteger(), nullable=True))
    op.add_column(
        "articles", sa.Column("lyrics_html", sa.Text(), server_default="", nullable=False)
    )
    op.add_column(
        "articles",
        sa.Column("external_url", sa.String(length=500), server_default="", nullable=False),
    )
    op.add_column(
        "articles", sa.Column("like_count", sa.BigInteger(), server_default="0", nullable=False)
    )
    op.add_column(
        "articles", sa.Column("comment_count", sa.BigInteger(), server_default="0", nullable=False)
    )
    op.add_column(
        "articles",
        sa.Column("rights_declared_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("articles", sa.Column("reviewed_by_user_id", sa.BigInteger(), nullable=True))
    op.add_column("articles", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "articles",
        sa.Column("review_note", sa.String(length=1000), server_default="", nullable=False),
    )
    for column in (
        "kind",
        "lyrics_html",
        "external_url",
        "like_count",
        "comment_count",
        "review_note",
    ):
        op.alter_column("articles", column, server_default=None)
    # Works published before this revision were the staff's own: their rights are declared.
    op.execute(
        "UPDATE articles SET rights_declared_at = COALESCE(published_at, created_at)"
        " WHERE status <> 'draft'"
    )
    op.create_foreign_key(
        op.f("fk_articles_owner_user_id_users"),
        "articles",
        "users",
        ["owner_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_articles_reviewed_by_user_id_users"),
        "articles",
        "users",
        ["reviewed_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_articles_owner_user_id"), "articles", ["owner_user_id"])
    op.create_index(
        "ix_articles_kind_status_published_at", "articles", ["kind", "status", "published_at"]
    )
    op.drop_constraint(op.f("ck_articles_status_valid"), "articles", type_="check")
    op.create_check_constraint(op.f("ck_articles_status_valid"), "articles", WORK_STATUSES)
    op.create_check_constraint(op.f("ck_articles_kind_valid"), "articles", WORK_KINDS)
    op.create_check_constraint(
        op.f("ck_articles_like_count_not_negative"), "articles", "like_count >= 0"
    )
    op.create_check_constraint(
        op.f("ck_articles_comment_count_not_negative"), "articles", "comment_count >= 0"
    )
    op.create_check_constraint(
        op.f("ck_articles_external_url_https"),
        "articles",
        "external_url = '' OR external_url ~ '^https://'",
    )
    op.create_check_constraint(
        op.f("ck_articles_submitted_has_rights"),
        "articles",
        "status = 'draft' OR rights_declared_at IS NOT NULL",
    )

    # --- social ---
    op.create_table(
        "work_likes",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("article_id", sa.BigInteger(), nullable=False),
        _created_at(),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_work_likes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["articles.id"],
            name=op.f("fk_work_likes_article_id_articles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "article_id", name=op.f("pk_work_likes")),
    )
    op.create_index(op.f("ix_work_likes_article_id"), "work_likes", ["article_id"])
    op.create_table(
        "work_saves",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("article_id", sa.BigInteger(), nullable=False),
        _created_at(),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_work_saves_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["articles.id"],
            name=op.f("fk_work_saves_article_id_articles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "article_id", name=op.f("pk_work_saves")),
    )
    op.create_table(
        "follows",
        sa.Column("follower_user_id", sa.BigInteger(), nullable=False),
        sa.Column("author_id", sa.BigInteger(), nullable=False),
        _created_at(),
        sa.ForeignKeyConstraint(
            ["follower_user_id"],
            ["users.id"],
            name=op.f("fk_follows_follower_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["authors.id"],
            name=op.f("fk_follows_author_id_authors"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("follower_user_id", "author_id", name=op.f("pk_follows")),
    )
    op.create_index(op.f("ix_follows_author_id"), "follows", ["author_id"])
    op.create_table(
        "comments",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("article_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("hidden_by_user_id", sa.BigInteger(), nullable=True),
        _created_at(),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "body !~ '^[[:space:]\\u00a0]*$'", name=op.f("ck_comments_body_not_blank")
        ),
        sa.CheckConstraint("char_length(body) <= 2000", name=op.f("ck_comments_body_length")),
        sa.CheckConstraint(
            "status IN ('visible', 'hidden')", name=op.f("ck_comments_status_valid")
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["articles.id"],
            name=op.f("fk_comments_article_id_articles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_comments_user_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["hidden_by_user_id"],
            ["users.id"],
            name=op.f("fk_comments_hidden_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_comments")),
    )
    op.create_index("ix_comments_article_id_created_at", "comments", ["article_id", "created_at"])
    op.create_index(op.f("ix_comments_user_id"), "comments", ["user_id"])
    op.create_table(
        "reports",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("reporter_user_id", sa.BigInteger(), nullable=True),
        sa.Column("target_type", sa.String(length=30), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(length=30), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        _created_at(),
        sa.Column("resolved_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "target_type IN ('work', 'comment', 'creator')",
            name=op.f("ck_reports_target_type_valid"),
        ),
        sa.CheckConstraint(
            "reason IN ('inappropriate', 'hate', 'insult', 'copyright', 'other')",
            name=op.f("ck_reports_reason_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'resolved', 'dismissed')", name=op.f("ck_reports_status_valid")
        ),
        sa.CheckConstraint("char_length(note) <= 1000", name=op.f("ck_reports_note_length")),
        sa.CheckConstraint(
            "(status = 'open') = (resolved_at IS NULL)",
            name=op.f("ck_reports_closed_has_resolved_at"),
        ),
        sa.ForeignKeyConstraint(
            ["reporter_user_id"],
            ["users.id"],
            name=op.f("fk_reports_reporter_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by_user_id"],
            ["users.id"],
            name=op.f("fk_reports_resolved_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reports")),
        sa.UniqueConstraint(
            "reporter_user_id", "target_type", "target_id", name=op.f("uq_reports_one_per_target")
        ),
    )
    op.create_index("ix_reports_status_created_at", "reports", ["status", "created_at"])
    op.create_table(
        "notifications",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("type", sa.String(length=30), nullable=False),
        sa.Column("actor_user_id", sa.BigInteger(), nullable=True),
        sa.Column("article_id", sa.BigInteger(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        _created_at(),
        sa.CheckConstraint(
            "type IN ('new_follower', 'like', 'comment', 'work_approved', 'work_rejected',"
            " 'new_work_from_followed')",
            name=op.f("ck_notifications_type_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_notifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_notifications_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["articles.id"],
            name=op.f("fk_notifications_article_id_articles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        "ix_notifications_user_id_created_at", "notifications", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("reports")
    op.drop_table("comments")
    op.drop_table("follows")
    op.drop_table("work_saves")
    op.drop_table("work_likes")

    op.drop_constraint(op.f("ck_articles_submitted_has_rights"), "articles", type_="check")
    op.drop_constraint(op.f("ck_articles_external_url_https"), "articles", type_="check")
    op.drop_constraint(op.f("ck_articles_comment_count_not_negative"), "articles", type_="check")
    op.drop_constraint(op.f("ck_articles_like_count_not_negative"), "articles", type_="check")
    op.drop_constraint(op.f("ck_articles_kind_valid"), "articles", type_="check")
    op.drop_constraint(op.f("ck_articles_status_valid"), "articles", type_="check")
    # Works that were pending or rejected go back to draft: the old schema knows only two states.
    op.execute("UPDATE articles SET status = 'draft' WHERE status IN ('pending', 'rejected')")
    op.create_check_constraint(op.f("ck_articles_status_valid"), "articles", OLD_WORK_STATUSES)
    op.drop_index("ix_articles_kind_status_published_at", table_name="articles")
    op.drop_index(op.f("ix_articles_owner_user_id"), table_name="articles")
    for column in (
        "review_note",
        "reviewed_at",
        "reviewed_by_user_id",
        "rights_declared_at",
        "comment_count",
        "like_count",
        "external_url",
        "lyrics_html",
        "owner_user_id",
        "kind",
    ):
        op.drop_column("articles", column)

    op.drop_table("creator_fields")
    for column in ("is_featured", "is_trusted", "headline", "user_id"):
        op.drop_column("authors", column)

    op.drop_column("users", "apple_sub")
    op.drop_column("users", "google_sub")
    op.execute(
        "ALTER TABLE auth_sessions RENAME CONSTRAINT fk_auth_sessions_user_id_users"
        " TO fk_auth_sessions_user_id_admin_users"
    )
    op.drop_constraint(op.f("ck_users_role_valid"), "users", type_="check")
    # Members and creators did not exist before: remove them (their sessions cascade).
    op.execute("DELETE FROM users WHERE role IN ('creator', 'member')")
    op.create_check_constraint(op.f("ck_admin_users_role_valid"), "users", OLD_ROLES)
    op.execute(
        "ALTER TABLE users RENAME CONSTRAINT ck_users_email_lower TO ck_admin_users_email_lower"
    )
    op.execute("ALTER TABLE users RENAME CONSTRAINT uq_users_email TO uq_admin_users_email")
    op.execute("ALTER TABLE users RENAME CONSTRAINT pk_users TO pk_admin_users")
    op.rename_table("users", "admin_users")
