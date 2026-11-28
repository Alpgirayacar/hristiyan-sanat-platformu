"""Creators' works and their moderation (docs/product-plan.md, spec 0004).

Rules:
  A creator has one profile (an `Author` tied to their user), made the first time they ask for it.
  They pick their fields; the fields decide which kinds they may upload (`FIELD_KINDS`). Staff
  (editor and up) may upload any kind.
  A creator sees, edits and deletes only their own works; anyone else's is "not found". They never
  set the status, the slug or the credits: those belong to this service and to moderators.
  Submitting needs the rights declaration and the kind's required content. A trusted creator's
  work is published at once; anyone else's waits in the moderation queue.
  A moderator approves (published) or rejects with a note (rejected). A rejected work is edited and
  submitted again. Every decision leaves a notification for the owner.
  A work links only files its creator uploaded, or keeps the file it already has (spec 0007):
  another creator's file is "not found", like a file that does not exist.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.core.clock import Clock
from app.core.errors import NotFoundError, RuleViolationError
from app.core.pagination import Page, PageRequest
from app.models.content import (
    CREATOR_FIELDS,
    KIND_ARTWORK,
    KIND_CARTOON,
    KIND_HYMN,
    REVIEW_NOTE_MAX_LENGTH,
    WORK_KINDS,
    WORK_STATUS_DRAFT,
    WORK_STATUS_PENDING,
    WORK_STATUS_PUBLISHED,
    WORK_STATUS_REJECTED,
    Article,
    Author,
    CreatorField,
)
from app.models.social import NOTIFY_WORK_APPROVED, NOTIFY_WORK_REJECTED, Notification
from app.repositories.unit_of_work import UnitOfWork
from app.service.articles import ArticleInput, ArticleQuery, ArticleService
from app.service.auth import EDITOR, Caller
from app.service.text import SlugGenerator, summarize

# What a creator may send when writing or editing their own work.
EDITABLE = frozenset(
    {
        "title",
        "summary",
        "body_html",
        "lyrics_html",
        "external_url",
        "category",
        "cover_file_id",
        "audio_file_id",
        "kind",
    }
)
IMAGE_KINDS = frozenset({KIND_CARTOON, KIND_ARTWORK})
# The work's one-file fields a creator may set (stored file ids).
FILE_FIELDS = ("cover_file_id", "audio_file_id")


@dataclass(frozen=True)
class ProfileInput:
    """The writer sign-up form (design 3). `None` leaves a public field as it is."""

    fields: list[str]
    accuracy_confirmed: bool
    display_name: str | None = None
    full_name: str | None = None
    headline: str | None = None
    bio: str | None = None
    pastor_name: str | None = None
    special_data_consent: bool = False
    birth_date: date | None = None
    city: str | None = None


def check_signup_rules(data: ProfileInput, today: date) -> list[str]:
    """The writer sign-up form's rules, shared by the panel profile and the site application
    (spec 0008). Returns the fields, sorted and without repeats."""
    if not data.accuracy_confirmed:
        raise RuleViolationError("accuracy_confirmation_required")
    unique = sorted(set(data.fields))
    if not unique or any(field not in CREATOR_FIELDS for field in unique):
        raise RuleViolationError("fields_invalid")
    if (data.pastor_name or "").strip() and not data.special_data_consent:
        raise RuleViolationError("special_data_consent_required")
    if data.birth_date is not None and not (date(1900, 1, 1) <= data.birth_date <= today):
        raise RuleViolationError("birth_date_invalid")
    if data.display_name is not None and not data.display_name.strip():
        raise RuleViolationError("name_required")
    return unique


@dataclass(frozen=True)
class WorkInput:
    kind: str
    title: str
    summary: str = ""
    body_html: str = ""
    lyrics_html: str = ""
    external_url: str = ""
    category: str | None = None
    cover_file_id: Any = None
    audio_file_id: Any = None


class WorkService:
    def __init__(
        self, uow: UnitOfWork, articles: ArticleService, slugs: SlugGenerator, clock: Clock
    ) -> None:
        self._uow = uow
        self._articles = articles
        self._slugs = slugs
        self._clock = clock

    # --- the creator's profile ---------------------------------------------------------

    def profile(self, caller: Caller) -> Author:
        """The caller's creator profile, made on first use (named after the user)."""
        user_id = self._person(caller)
        author = self._uow.authors.by_user(user_id)
        if author is not None:
            return author
        user = self._uow.users.get(user_id)
        if user is None:
            raise NotFoundError("user", str(user_id))
        name = user.name or user.email.split("@")[0]
        repository = self._uow.authors
        author = Author(
            name=name,
            slug=self._slugs.unique(name, repository.slug_taken, "creator"),
            user_id=user_id,
        )
        repository.add(author)
        self._uow.commit()
        return author

    def update_profile(self, caller: Caller, data: ProfileInput) -> Author:
        """The writer sign-up form. The pastor's name needs explicit consent (KVKK art. 6);
        clearing the name withdraws the consent."""
        unique = check_signup_rules(data, self._clock.now().date())
        author = self.profile(caller)
        pastor_name = (data.pastor_name or "").strip()
        author.field_links = [CreatorField(author_id=author.id, field=f) for f in unique]
        if data.display_name is not None:
            if not data.display_name.strip():
                raise RuleViolationError("name_required")
            author.name = data.display_name.strip()[:200]
        if data.headline is not None:
            author.headline = data.headline.strip()[:200]
            author.title = author.headline
        if data.bio is not None:
            author.bio = data.bio.strip()
        if data.full_name is not None:
            user = self._uow.users.get(self._person(caller))
            if user is not None:
                user.name = data.full_name.strip()[:200]
        author.pastor_name = pastor_name[:200]
        if pastor_name:
            author.special_data_consent_at = author.special_data_consent_at or self._clock.now()
        else:
            author.special_data_consent_at = None
        author.birth_date = data.birth_date
        author.city = (data.city or "").strip()[:100]
        self._uow.commit()
        return author

    def allowed_kinds(self, caller: Caller) -> list[str]:
        if caller.at_least(EDITOR):
            return list(WORK_KINDS)
        author = self._uow.authors.by_user(self._person(caller))
        if author is None:
            return []
        return [kind for kind in WORK_KINDS if author.may_upload(kind)]

    # --- the creator's own works ------------------------------------------------------------

    def mine(self, caller: Caller, page: PageRequest) -> Page[Article]:
        query = ArticleQuery(owner_user_id=self._person(caller), sort="created")
        return self._articles.search(query, page, published_only=False)

    def get_own(self, caller: Caller, slug: str) -> Article:
        work = self._uow.articles.by_slug(slug)
        if work is None or work.owner_user_id != self._person(caller):
            # Someone else's work is not found: no probing which slugs exist.
            raise NotFoundError("work", slug)
        return work

    def create(self, caller: Caller, data: WorkInput) -> Article:
        self._check_kind(caller, data.kind)
        self._check_files(caller, vars(data), None)
        author = self.profile(caller)
        return self._articles.create(
            ArticleInput(
                title=data.title,
                summary=data.summary,
                body_html=data.body_html,
                category=data.category,
                authors=[author.slug],
                cover_file_id=data.cover_file_id,
                audio_file_id=data.audio_file_id,
                kind=data.kind,
                lyrics_html=data.lyrics_html,
                external_url=data.external_url,
                owner_user_id=author.user_id,
            )
        )

    def update(self, caller: Caller, slug: str, changes: dict[str, Any]) -> Article:
        work = self.get_own(caller, slug)
        unknown = set(changes) - EDITABLE
        if unknown:
            raise RuleViolationError("field_not_editable", ", ".join(sorted(unknown)))
        if changes.get("kind") is not None:
            self._check_kind(caller, changes["kind"])
        self._check_files(caller, changes, work)
        if work.status == WORK_STATUS_PUBLISHED and not self._skips_review(caller):
            # An approved work edited by its creator is reviewed again before it shows. Set
            # before the save, so the new content is never live for a moment (same commit).
            work.status = WORK_STATUS_PENDING
            work.review_note = ""
        return self._articles.update(work.slug, changes)

    def _skips_review(self, caller: Caller) -> bool:
        """Editors and up, and trusted creators, publish without review."""
        if caller.at_least(EDITOR):
            return True
        author = self._uow.authors.by_user(self._person(caller))
        return author is not None and author.is_trusted

    def delete(self, caller: Caller, slug: str) -> None:
        work = self.get_own(caller, slug)
        self._articles.delete(work.slug)

    def submit(self, caller: Caller, slug: str, rights_declared: bool) -> Article:
        work = self.get_own(caller, slug)
        if not rights_declared:
            raise RuleViolationError("rights_declaration_required")
        if work.status not in (WORK_STATUS_DRAFT, WORK_STATUS_REJECTED):
            raise RuleViolationError("work_not_submittable")
        self._check_content(work)
        now = self._clock.now()
        work.rights_declared_at = now
        work.review_note = ""
        author = self._uow.authors.by_user(self._person(caller))
        if author is not None and author.is_trusted:
            work.status = WORK_STATUS_PUBLISHED
            work.published_at = work.published_at or now
        else:
            work.status = WORK_STATUS_PENDING
        self._uow.commit()
        return work

    # --- moderation ----------------------------------------------------------------------

    def queue(self, page: PageRequest) -> Page[Article]:
        query = ArticleQuery(status=WORK_STATUS_PENDING, sort="created")
        return self._articles.search(query, page, published_only=False)

    def approve(self, moderator: Caller, slug: str) -> Article:
        work = self._pending(slug)
        # The content may have changed since it was submitted (a hymn's audio removed).
        self._check_content(work)
        now = self._clock.now()
        work.status = WORK_STATUS_PUBLISHED
        work.published_at = work.published_at or now
        self._decided(work, moderator, now, NOTIFY_WORK_APPROVED)
        self._uow.commit()
        return work

    def reject(self, moderator: Caller, slug: str, note: str) -> Article:
        note = note.strip()
        if not note:
            raise RuleViolationError("review_note_required")
        work = self._pending(slug)
        work.status = WORK_STATUS_REJECTED
        work.review_note = note[:REVIEW_NOTE_MAX_LENGTH]
        self._decided(work, moderator, self._clock.now(), NOTIFY_WORK_REJECTED)
        self._uow.commit()
        return work

    def mark_creator(self, slug: str, trusted: bool | None, featured: bool | None) -> Author:
        """Admins: trusted creators publish without review; featured ones are shown first."""
        author = self._uow.authors.by_slug(slug)
        if author is None:
            raise NotFoundError("creator", slug)
        if trusted is not None:
            author.is_trusted = trusted
        if featured is not None:
            author.is_featured = featured
        self._uow.commit()
        return author

    # --- helpers -------------------------------------------------------------------------

    @staticmethod
    def _person(caller: Caller) -> int:
        if caller.user_id is None:
            raise RuleViolationError("person_required")
        return caller.user_id

    def _check_files(self, caller: Caller, values: dict[str, Any], work: Article | None) -> None:
        """Each file sent must be the caller's own upload, or the file the work already has
        (a staff member may have set it). Anything else is "not found": no probing of ids."""
        user_id = self._person(caller)
        for name in FILE_FIELDS:
            wanted = values.get(name)
            if wanted is None:
                continue
            public_id = wanted if isinstance(wanted, uuid.UUID) else uuid.UUID(str(wanted))
            found = self._uow.files.by_public_id(public_id)
            if found is None:
                continue  # the article service answers file_not_found
            if found.uploaded_by_user_id == user_id:
                continue
            if work is not None and getattr(work, name) == found.id:
                continue
            raise NotFoundError("file", public_id)

    def _check_kind(self, caller: Caller, kind: str) -> None:
        if kind not in WORK_KINDS:
            raise RuleViolationError("kind_invalid")
        if kind not in self.allowed_kinds(caller):
            raise RuleViolationError("kind_not_allowed")

    @staticmethod
    def _check_content(work: Article) -> None:
        """The content each kind cannot be submitted without."""
        if work.kind == KIND_HYMN:
            if work.audio_file_id is None:
                raise RuleViolationError("audio_required")
            if work.cover_file_id is None:
                raise RuleViolationError("cover_required")
        elif work.kind in IMAGE_KINDS:
            if work.cover_file_id is None:
                raise RuleViolationError("image_required")
        elif not summarize(work.body_html, 1):
            raise RuleViolationError("body_required")

    def _pending(self, slug: str) -> Article:
        work = self._uow.articles.by_slug(slug)
        if work is None:
            raise NotFoundError("work", slug)
        if work.status != WORK_STATUS_PENDING:
            raise RuleViolationError("work_not_pending")
        return work

    def _decided(self, work: Article, moderator: Caller, now: Any, kind: str) -> None:
        work.reviewed_by_user_id = moderator.user_id
        work.reviewed_at = now
        if work.owner_user_id is not None:
            self._uow.session.add(
                Notification(
                    user_id=work.owner_user_id,
                    type=kind,
                    actor_user_id=moderator.user_id,
                    article_id=work.id,
                )
            )
