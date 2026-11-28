"""Creator applications (spec 0008): the sign-up form on the site, decided in the panel.

Anyone may apply from the site without signing in. An admin approves (a creator account is opened
for the address, the form's details become its profile) or rejects with a note. Only one
application per address may wait at a time. Like the creator profile, `pastor_name`, `birth_date`,
`city` and `email` are PRIVATE: never shown on the site. The pastor's name is kept only with the
applicant's explicit consent (KVKK art. 6), which the table checks.
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    CODE_MAX_LENGTH,
    EMAIL_MAX_LENGTH,
    NAME_MAX_LENGTH,
    Entity,
    TimestampMixin,
    not_blank,
    one_of,
)
from app.models.content import CITY_MAX_LENGTH, REVIEW_NOTE_MAX_LENGTH

APPLICATION_PENDING = "pending"
APPLICATION_APPROVED = "approved"
APPLICATION_REJECTED = "rejected"
APPLICATION_STATUSES = (APPLICATION_PENDING, APPLICATION_APPROVED, APPLICATION_REJECTED)
BIO_MAX_LENGTH = 5000


class CreatorApplication(TimestampMixin, Entity):
    __tablename__ = "creator_applications"
    __table_args__ = (
        CheckConstraint(one_of("status", APPLICATION_STATUSES), name="status_valid"),
        CheckConstraint(not_blank("display_name"), name="display_name_not_blank"),
        CheckConstraint("email = lower(email)", name="email_lower"),
        CheckConstraint(
            "pastor_name = '' OR special_data_consent_at IS NOT NULL",
            name="pastor_name_needs_consent",
        ),
        # One waiting application per address.
        Index(
            "uq_creator_applications_pending_email",
            "email",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH), index=True)
    # The public name on the site (the form's "Kullanici Adi").
    display_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    full_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), default="")
    # Creator fields (app.models.content.CREATOR_FIELDS), at least one.
    fields: Mapped[list[str]] = mapped_column(JSONB)
    bio: Mapped[str] = mapped_column(Text, default="")
    pastor_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), default="")
    special_data_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    birth_date: Mapped[date | None] = mapped_column(Date)
    city: Mapped[str] = mapped_column(String(CITY_MAX_LENGTH), default="")
    accuracy_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(
        String(CODE_MAX_LENGTH), default=APPLICATION_PENDING, index=True
    )
    review_note: Mapped[str] = mapped_column(String(REVIEW_NOTE_MAX_LENGTH), default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    # The account opened on approval.
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
