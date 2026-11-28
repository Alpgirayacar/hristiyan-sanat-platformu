"""Works and their taxonomy. The template's names are kept; in this project they mean:

- `Article` = a WORK of any kind (poem, hymn, prayer, article, ...). `kind` is its form.
- `Category` = a TOPIC (Christmas, Hope, Faith, ...). Optional: a hymn may have no topic.
- `Author` = a CREATOR PROFILE, tied to its user. The fields the creator picks (`CreatorField`)
  decide which kinds they may upload.

A work belongs to at most one topic (topics form a tree), has any number of tags and an ordered
list of creators. Its body and lyrics are HTML that the service layer has already cleaned with an
allow-list. Cover, audio, gallery images and documents are stored files (app.models.files).

Moderation: draft -> pending -> published, or pending -> rejected (edit and resubmit). A trusted
creator's submission skips pending. The service layer runs the transitions; the table only
guarantees the states are known, that nothing leaves draft without a rights declaration and that
a published work has a publication time.
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import (
    CODE_MAX_LENGTH,
    NAME_MAX_LENGTH,
    PATH_MAX_LENGTH,
    TITLE_MAX_LENGTH,
    Base,
    Entity,
    PublishableMixin,
    SlugMixin,
    TimestampMixin,
    not_blank,
    one_of,
    publishable_checks,
    slug_format,
)
from app.models.files import StoredFile

SUMMARY_MAX_LENGTH = 500
SEO_TITLE_MAX_LENGTH = 70
SEO_DESCRIPTION_MAX_LENGTH = 160
VISITOR_HASH_LENGTH = 64
HEADLINE_MAX_LENGTH = 200
CITY_MAX_LENGTH = 100
REVIEW_NOTE_MAX_LENGTH = 1000

# A work's form. Fixed: the site's main menu. A new kind is one constant and one migration.
KIND_ARTICLE = "article"
KIND_PROSE = "prose"
KIND_POEM = "poem"
KIND_PRAYER = "prayer"
KIND_STORY = "story"
KIND_TESTIMONY = "testimony"
KIND_CARTOON = "cartoon"
KIND_ARTWORK = "artwork"
KIND_HYMN = "hymn"
WORK_KINDS = (
    KIND_ARTICLE,
    KIND_PROSE,
    KIND_POEM,
    KIND_PRAYER,
    KIND_STORY,
    KIND_TESTIMONY,
    KIND_CARTOON,
    KIND_ARTWORK,
    KIND_HYMN,
)

# What a creator does; picked at their first panel sign-in, changed by an admin.
FIELD_WRITER = "writer"
FIELD_POET = "poet"
FIELD_STORYTELLER = "storyteller"
FIELD_MUSICIAN = "musician"
FIELD_ILLUSTRATOR = "illustrator"
FIELD_WITNESS = "witness"
CREATOR_FIELDS = (
    FIELD_WRITER,
    FIELD_POET,
    FIELD_STORYTELLER,
    FIELD_MUSICIAN,
    FIELD_ILLUSTRATOR,
    FIELD_WITNESS,
)
# The kinds each field may upload (enforced by the service layer; editors and up upload any kind).
FIELD_KINDS: dict[str, tuple[str, ...]] = {
    FIELD_WRITER: (KIND_ARTICLE, KIND_PROSE, KIND_PRAYER),
    FIELD_POET: (KIND_POEM,),
    FIELD_STORYTELLER: (KIND_STORY,),
    FIELD_MUSICIAN: (KIND_HYMN,),
    FIELD_ILLUSTRATOR: (KIND_CARTOON, KIND_ARTWORK),
    FIELD_WITNESS: (KIND_TESTIMONY,),
}

WORK_STATUS_DRAFT = "draft"
WORK_STATUS_PENDING = "pending"
WORK_STATUS_PUBLISHED = "published"
WORK_STATUS_REJECTED = "rejected"
WORK_STATUSES = (
    WORK_STATUS_DRAFT,
    WORK_STATUS_PENDING,
    WORK_STATUS_PUBLISHED,
    WORK_STATUS_REJECTED,
)


class Category(SlugMixin, TimestampMixin, Entity):
    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint(not_blank("name"), name="name_not_blank"),
        CheckConstraint(slug_format(), name="slug_format"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_own_parent"),
    )

    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    description: Mapped[str] = mapped_column(Text, default="")
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("categories.id", ondelete="RESTRICT"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)


class Tag(SlugMixin, TimestampMixin, Entity):
    __tablename__ = "tags"
    __table_args__ = (
        CheckConstraint(not_blank("name"), name="name_not_blank"),
        CheckConstraint(slug_format(), name="slug_format"),
    )

    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))


class Author(SlugMixin, TimestampMixin, Entity):
    """A creator profile. `user_id` is empty for a profile the staff keep (no account behind it).

    `pastor_name`, `birth_date` and `city` come from the writer sign-up form and are PRIVATE: never
    shown on the site nor sent to the site key. A pastor's or priest's name can reveal the
    creator's religious belief, special category data under KVKK art. 6: it is stored only with
    the creator's explicit consent (`special_data_consent_at`, checked by the table).
    """

    __tablename__ = "authors"
    __table_args__ = (
        CheckConstraint(not_blank("name"), name="name_not_blank"),
        CheckConstraint(slug_format(), name="slug_format"),
        CheckConstraint(
            "pastor_name = '' OR special_data_consent_at IS NOT NULL",
            name="pastor_name_needs_consent",
        ),
    )

    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    title: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    avatar_file_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("stored_files.id", ondelete="SET NULL")
    )

    # One profile per user. Deleting the user keeps the profile and its credits.
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), unique=True
    )
    headline: Mapped[str] = mapped_column(String(HEADLINE_MAX_LENGTH), default="")
    # Set by an admin: the creator's submissions are published without review.
    is_trusted: Mapped[bool] = mapped_column(default=False)
    # Set by an admin: shown among the site's featured creators.
    is_featured: Mapped[bool] = mapped_column(default=False)
    # Private sign-up details (see the class docstring).
    pastor_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), default="")
    birth_date: Mapped[date | None] = mapped_column(Date)
    city: Mapped[str] = mapped_column(String(CITY_MAX_LENGTH), default="")
    special_data_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    avatar: Mapped[StoredFile | None] = relationship(lazy="joined")
    field_links: Mapped[list[CreatorField]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="CreatorField.field"
    )

    @property
    def fields(self) -> list[str]:
        return [link.field for link in self.field_links]

    def may_upload(self, kind: str) -> bool:
        return any(kind in FIELD_KINDS[field] for field in self.fields)


class CreatorField(Base):
    """One field (writer, poet, musician, ...) of a creator profile."""

    __tablename__ = "creator_fields"
    __table_args__ = (CheckConstraint(one_of("field", CREATOR_FIELDS), name="field_valid"),)

    author_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("authors.id", ondelete="CASCADE"), primary_key=True
    )
    field: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH), primary_key=True)


article_tags = Table(
    "article_tags",
    Base.metadata,
    Column(
        "article_id",
        BigInteger,
        ForeignKey("articles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("tag_id", BigInteger, ForeignKey("tags.id", ondelete="RESTRICT"), primary_key=True),
)


class ArticleAuthor(Base):
    """An author of an article, in the order they are credited."""

    __tablename__ = "article_authors"
    __table_args__ = (CheckConstraint("position >= 0", name="position_not_negative"),)

    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    author_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("authors.id", ondelete="RESTRICT"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)

    author: Mapped[Author] = relationship(lazy="joined")


class Article(SlugMixin, PublishableMixin, TimestampMixin, Entity):
    __tablename__ = "articles"
    __table_args__ = (
        CheckConstraint(not_blank("title"), name="title_not_blank"),
        CheckConstraint(slug_format(), name="slug_format"),
        CheckConstraint(one_of("status", WORK_STATUSES), name="status_valid"),
        CheckConstraint(publishable_checks()[1], name="published_has_date"),
        CheckConstraint(one_of("kind", WORK_KINDS), name="kind_valid"),
        CheckConstraint("view_count >= 0", name="view_count_not_negative"),
        CheckConstraint("like_count >= 0", name="like_count_not_negative"),
        CheckConstraint("comment_count >= 0", name="comment_count_not_negative"),
        # Only https links (a hymn's YouTube video); never javascript:, data: or plain http.
        CheckConstraint(
            "external_url = '' OR external_url ~ '^https://'", name="external_url_https"
        ),
        # A hymn is listened to: it is never published without its audio file.
        CheckConstraint(
            "status <> 'published' OR kind <> 'hymn' OR audio_file_id IS NOT NULL",
            name="published_hymn_has_audio",
        ),
        # Nothing leaves draft without the uploader's rights declaration.
        CheckConstraint(
            "status = 'draft' OR rights_declared_at IS NOT NULL", name="submitted_has_rights"
        ),
        Index("ix_articles_status_published_at", "status", "published_at"),
        Index("ix_articles_kind_status_published_at", "kind", "status", "published_at"),
    )

    title: Mapped[str] = mapped_column(String(TITLE_MAX_LENGTH))
    summary: Mapped[str] = mapped_column(String(SUMMARY_MAX_LENGTH), default="")
    body_html: Mapped[str] = mapped_column(Text, default="")
    seo_title: Mapped[str] = mapped_column(String(SEO_TITLE_MAX_LENGTH), default="")
    seo_description: Mapped[str] = mapped_column(String(SEO_DESCRIPTION_MAX_LENGTH), default="")
    category_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    cover_file_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("stored_files.id", ondelete="SET NULL")
    )
    audio_file_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("stored_files.id", ondelete="SET NULL")
    )
    view_count: Mapped[int] = mapped_column(BigInteger, default=0)
    kind: Mapped[str] = mapped_column(String(CODE_MAX_LENGTH), default=KIND_ARTICLE)
    # Who uploaded it: the only creator who may edit it (staff may edit any work).
    owner_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    lyrics_html: Mapped[str] = mapped_column(Text, default="")
    external_url: Mapped[str] = mapped_column(String(PATH_MAX_LENGTH), default="")
    # Kept by the service layer in the same transaction as the like / comment row.
    like_count: Mapped[int] = mapped_column(BigInteger, default=0)
    comment_count: Mapped[int] = mapped_column(BigInteger, default=0)
    # When the uploader declared the work is their own (required to submit).
    rights_declared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str] = mapped_column(String(REVIEW_NOTE_MAX_LENGTH), default="")

    category: Mapped[Category | None] = relationship(lazy="joined")
    cover: Mapped[StoredFile | None] = relationship(foreign_keys=[cover_file_id], lazy="joined")
    audio: Mapped[StoredFile | None] = relationship(foreign_keys=[audio_file_id], lazy="joined")
    tags: Mapped[list[Tag]] = relationship(
        secondary=article_tags, lazy="selectin", order_by=Tag.name
    )
    author_links: Mapped[list[ArticleAuthor]] = relationship(
        lazy="selectin",
        order_by=ArticleAuthor.position,
        cascade="all, delete-orphan",
    )

    @property
    def authors(self) -> list[Author]:
        return [link.author for link in self.author_links]


class ArticleView(Base):
    """De-duplication of the view counter: one count per visitor hash per window."""

    __tablename__ = "article_views"

    article_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    visitor_hash: Mapped[str] = mapped_column(String(VISITOR_HASH_LENGTH), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
