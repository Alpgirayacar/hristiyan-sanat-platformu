"""What signed-in members do around works: like, save, follow (spec 0005).

Rules:
  Only published works can be liked or saved; anything else is "not found" (no probing drafts).
  Pressing twice changes nothing: adding an existing like / save / follow, or removing a missing
  one, is a no-op, and the like counter moves only when a row really appeared or went.
  Nobody follows their own creator profile.
  A new like or follower leaves a notification for the work's owner / the creator, never for
  oneself, and only once per person and work (or creator): like, unlike, like again does not
  notify again.
"""

from dataclasses import dataclass
from datetime import timedelta

from app.core.clock import Clock
from app.core.errors import NotFoundError, RuleViolationError
from app.core.pagination import Page, PageRequest
from app.models.content import (
    KIND_ARTWORK,
    KIND_CARTOON,
    Article,
    Author,
)
from app.models.social import NOTIFY_LIKE, NOTIFY_NEW_FOLLOWER, Notification
from app.repositories.unit_of_work import UnitOfWork
from app.service.auth import Caller

DISCOVER_WINDOW = timedelta(days=7)
IMAGE_KINDS = (KIND_CARTOON, KIND_ARTWORK)


@dataclass(frozen=True)
class Discover:
    """The home page's picks: the week's favourite work, creator and image."""

    favorite: Article | None
    top_creator: Author | None
    top_image: Article | None


@dataclass(frozen=True)
class WorkState:
    liked: bool
    saved: bool
    like_count: int
    # Slugs of the work's creators the member follows.
    following: list[str]


class SocialService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    def discover(self) -> Discover:
        """Most liked in the last 7 days; falls back to the most liked ever."""
        since = self._clock.now() - DISCOVER_WINDOW
        likes = self._uow.likes
        return Discover(
            favorite=likes.top_work(since),
            top_creator=likes.top_creator(since),
            top_image=likes.top_work(since, IMAGE_KINDS),
        )

    # --- likes and saves ---------------------------------------------------------------

    def like(self, caller: Caller, slug: str) -> WorkState:
        work = self._published(slug)
        user_id = self._person(caller)
        if self._uow.likes.add_if_new(user_id, work.id):
            self._uow.likes.move_counter(work.id, 1)
            self._notify(work.owner_user_id, NOTIFY_LIKE, user_id, work.id)
        self._uow.commit()
        return self.state(caller, slug)

    def unlike(self, caller: Caller, slug: str) -> WorkState:
        work = self._published(slug)
        if self._uow.likes.remove(self._person(caller), work.id):
            self._uow.likes.move_counter(work.id, -1)
        self._uow.commit()
        return self.state(caller, slug)

    def save(self, caller: Caller, slug: str) -> WorkState:
        work = self._published(slug)
        self._uow.saves.add_if_new(self._person(caller), work.id)
        self._uow.commit()
        return self.state(caller, slug)

    def unsave(self, caller: Caller, slug: str) -> WorkState:
        work = self._published(slug)
        self._uow.saves.remove(self._person(caller), work.id)
        self._uow.commit()
        return self.state(caller, slug)

    def saved(self, caller: Caller, page: PageRequest) -> Page[Article]:
        return self._uow.saves.saved_works(self._person(caller), page)

    # --- follows -------------------------------------------------------------------------

    def follow(self, caller: Caller, creator_slug: str) -> Author:
        creator = self._creator(creator_slug)
        user_id = self._person(caller)
        if creator.user_id == user_id:
            raise RuleViolationError("cannot_follow_self")
        if self._uow.follows.add_if_new(user_id, creator.id):
            self._notify(creator.user_id, NOTIFY_NEW_FOLLOWER, user_id, None)
        self._uow.commit()
        return creator

    def unfollow(self, caller: Caller, creator_slug: str) -> Author:
        creator = self._creator(creator_slug)
        self._uow.follows.remove(self._person(caller), creator.id)
        self._uow.commit()
        return creator

    def following(self, caller: Caller) -> list[Author]:
        return self._uow.follows.followed(self._person(caller))

    # --- what the member did on one work ---------------------------------------------------

    def state(self, caller: Caller, slug: str) -> WorkState:
        work = self._published(slug)
        user_id = self._person(caller)
        self._uow.session.refresh(work, ["like_count"])
        authors = work.authors
        followed = self._uow.follows.followed_among(user_id, [a.id for a in authors])
        return WorkState(
            liked=self._uow.likes.has(user_id, work.id),
            saved=self._uow.saves.has(user_id, work.id),
            like_count=work.like_count,
            following=[a.slug for a in authors if a.id in followed],
        )

    # --- helpers -------------------------------------------------------------------------

    @staticmethod
    def _person(caller: Caller) -> int:
        if caller.user_id is None:
            raise RuleViolationError("person_required")
        return caller.user_id

    def _published(self, slug: str) -> Article:
        work = self._uow.articles.by_slug(slug)
        if work is None or not self._uow.articles.is_visible(work.id):
            raise NotFoundError("work", slug)
        return work

    def _creator(self, slug: str) -> Author:
        creator = self._uow.authors.by_slug(slug)
        if creator is None:
            raise NotFoundError("creator", slug)
        return creator

    def _notify(self, to: int | None, kind: str, actor: int, article_id: int | None) -> None:
        if to is None or to == actor:
            return
        if self._uow.notifications.exists_for(to, kind, actor, article_id):
            return
        self._uow.session.add(
            Notification(user_id=to, type=kind, actor_user_id=actor, article_id=article_id)
        )
