"""What signed-in members do around works: likes, saves, follows, comments, reports, notifications.

Every row names the member who made it. A like, a save and a follow are a fact (exists or not), so
their key is the pair itself: the same person cannot like a work twice, even under a race. The
counters on `articles` (like_count, comment_count) are moved by the service layer in the same
transaction as these rows.

Reports point at a work, a comment or a creator profile by type + id (no foreign key: the target
may be deleted while the report stays as a record). Notifications are an in-app list only; there
is no push in the first version.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import CODE_MAX_LENGTH, Base, Entity, TimestampMixin, not_blank, one_of

COMMENT_MAX_LENGTH = 2000
REPORT_NOTE_MAX_LENGTH = 1000

COMMENT_VISIBLE = "visible"
COMMENT_HIDDEN = "hidden"
COMMENT_STATUSES = (COMMENT_VISIBLE, COMMENT_HIDDEN)

TARGET_WORK = "work"
TARGET_COMMENT = "comment"
TARGET_CREATOR = "creator"
REPORT_TARGETS = (TARGET_WORK, TARGET_COMMENT, TARGET_CREATOR)

REASON_INAPPROPRIATE = "inappropriate"
REASON_HATE = "hate"
REASON_INSULT = "insult"
REASON_COPYRIGHT = "copyright"
REASON_OTHER = "other"
REPORT_REASONS = (REASON_INAPPROPRIATE, REASON_HATE, REASON_INSULT, REASON_COPYRIGHT, REASON_OTHER)

REPORT_OPEN = "open"
REPORT_RESOLVED = "resolved"
REPORT_DISMISSED = "dismissed"
REPORT_STATUSES = (REPORT_OPEN, REPORT_RESOLVED, REPORT_DISMISSED)

NOTIFY_NEW_FOLLOWER = "new_follower"
NOTIFY_LIKE = "like"
NOTIFY_COMMENT = "comment"
NOTIFY_WORK_APPROVED = "work_approved"
NOTIFY_WORK_REJECTED = "work_rejected"
NOTIFY_NEW_WORK = "new_work_from_followed"
NOTIFICATION_TYPES = (
    NOTIFY_NEW_FOLLOWER,
    NOTIFY_LIKE,
    NOTIFY_COMMENT,
    NOTIFY_WORK_APPROVED,
    NOTIFY_WORK_REJECTED,
    NOTIFY_NEW_WORK,
)


class WorkLike(Base):
    __tablename__ = "work_likes"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WorkSave(Base):
    """A work a member kept for later (their "saved" list)."""

    __tablename__ = "work_saves"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Follow(Base):
    """A member follows a creator profile. Following one's own profile is refused by the service."""

    __tablename__ = "follows"

    follower_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    author_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("authors.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Comment(TimestampMixin, Entity):
    """Plain text only (never HTML): the site escapes it like any other text."""

    __tablename__ = "comments"
    __table_args__ = (
        CheckConstraint(not_blank("body"), name="body_not_blank"),
        CheckConstraint(f"char_length(body) <= {COMMENT_MAX_LENGTH}", name="body_length"),
        CheckConstraint(one_of("status", COMMENT_STATUSES), name="status_valid"),
        Index("ix_comments_article_id_created_at", "article_id", "created_at"),
    )

    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE")
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH), default=COMMENT_VISIBLE)
    hidden_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )


class Report(Entity):
    """A member's complaint about a work, a comment or a creator; closed by an admin."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(one_of("target_type", REPORT_TARGETS), name="target_type_valid"),
        CheckConstraint(one_of("reason", REPORT_REASONS), name="reason_valid"),
        CheckConstraint(one_of("status", REPORT_STATUSES), name="status_valid"),
        CheckConstraint(f"char_length(note) <= {REPORT_NOTE_MAX_LENGTH}", name="note_length"),
        CheckConstraint("(status = 'open') = (resolved_at IS NULL)", name="closed_has_resolved_at"),
        # One report per member per target: repeated clicks cannot flood the queue.
        UniqueConstraint(
            "reporter_user_id", "target_type", "target_id", name="uq_reports_one_per_target"
        ),
        Index("ix_reports_status_created_at", "status", "created_at"),
    )

    reporter_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    target_type: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH))
    target_id: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH))
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH), default=REPORT_OPEN)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Notification(Entity):
    """One line in a user's in-app notification list."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(one_of("type", NOTIFICATION_TYPES), name="type_valid"),
        Index("ix_notifications_user_id_created_at", "user_id", "created_at"),
    )

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH))
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    article_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE")
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
