"""Every signed-in person and their sign-in sessions (docs/security.md, AuthN / AuthZ).

One table holds everyone: members (site and mobile app), creators (upload in the panel) and the
staff roles (editor, admin, superadmin). Users sign in with Google or Apple: no password is ever
stored. A sign-in opens an `AuthSession`;
the session hands out one refresh token at a time (rotation). Presenting a refresh token that was
already used revokes the whole session (reuse detection). Access tokens name their session, so
revoking it signs the client out within one request.
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import (
    CODE_MAX_LENGTH,
    EMAIL_MAX_LENGTH,
    NAME_MAX_LENGTH,
    Entity,
    TimestampMixin,
    one_of,
)

ROLE_SUPERADMIN = "superadmin"
ROLE_ADMIN = "admin"
ROLE_EDITOR = "editor"
# Uploads works in the panel, only of the kinds their creator fields allow (app.models.content).
ROLE_CREATOR = "creator"
# Signed in on the site or the mobile app: likes, saves, follows, comments, reports.
ROLE_MEMBER = "member"
# Highest first; a role includes everything the roles after it may do.
ROLES = (ROLE_SUPERADMIN, ROLE_ADMIN, ROLE_EDITOR, ROLE_CREATOR, ROLE_MEMBER)
# Roles that may use the panel at all.
PANEL_ROLES = (ROLE_SUPERADMIN, ROLE_ADMIN, ROLE_EDITOR, ROLE_CREATOR)

PROVIDER_SUBJECT_MAX_LENGTH = 255

CLIENT_MAX_LENGTH = 30
TOKEN_HASH_LENGTH = 64  # sha256 hex


class User(TimestampMixin, Entity):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(one_of("role", ROLES), name="role_valid"),
        # Stored lower-case so the unique index is case-insensitive.
        CheckConstraint("email = lower(email)", name="email_lower"),
    )

    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH), unique=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), default="")
    role: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH), default=ROLE_MEMBER)
    # The identity provider's stable subject ("sub"). An Apple address may be a private relay that
    # changes, so the subject, not the address, is what ties a sign-in to this row.
    google_sub: Mapped[str | None] = mapped_column(String(PROVIDER_SUBJECT_MAX_LENGTH), unique=True)
    apple_sub: Mapped[str | None] = mapped_column(String(PROVIDER_SUBJECT_MAX_LENGTH), unique=True)
    # False = blocked: cannot sign in, sessions revoked, works hidden on the site.
    is_active: Mapped[bool] = mapped_column(default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthSession(Entity):
    __tablename__ = "auth_sessions"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Which kind of client opened it ("panel", "mobile", ...): shown to the user, never trusted.
    client: Mapped[str] = mapped_column(String(CLIENT_MAX_LENGTH))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(lazy="joined")

    def is_active_at(self, now: datetime) -> bool:
        return self.revoked_at is None and self.expires_at > now


class RefreshToken(Entity):
    __tablename__ = "refresh_tokens"

    session_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auth_sessions.id", ondelete="CASCADE"), index=True
    )
    # Only the sha256 of the token is stored: a database leak does not leak usable tokens.
    token_hash: Mapped[str] = mapped_column(String(TOKEN_HASH_LENGTH), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    session: Mapped[AuthSession] = relationship(lazy="joined")


AUDIT_PATH_MAX_LENGTH = 500


class AuditLog(Entity):
    """A row per change a panel user made: who, when, what, the outcome. No body, no IP."""

    __tablename__ = "audit_log"

    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH))
    role: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH))
    method: Mapped[str] = mapped_column(String(10))
    path: Mapped[str] = mapped_column(String(AUDIT_PATH_MAX_LENGTH))
    status: Mapped[int]
