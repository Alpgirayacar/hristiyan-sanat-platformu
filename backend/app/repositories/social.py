"""Likes, saves, follows and notifications. Adding is "insert if new" (ON CONFLICT DO NOTHING) and
removing is a plain delete, so a double click or two parallel requests leave exactly one row, and
the returned flag tells the service whether a counter must move."""

from datetime import datetime
from typing import Any

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core.pagination import Page, PageRequest
from app.models.content import WORK_STATUS_PUBLISHED, Article, ArticleAuthor, Author
from app.models.social import Follow, Notification, WorkLike, WorkSave
from app.repositories.base import SqlRepository
from app.repositories.content import creator_is_active, owner_is_active


class _PairRepository[T: (WorkLike, WorkSave)](SqlRepository[T]):
    def add_if_new(self, user_id: int, article_id: int) -> bool:
        statement = (
            insert(self.model)
            .values(user_id=user_id, article_id=article_id)
            .on_conflict_do_nothing()
            .returning(self.model.article_id)
        )
        return self.session.execute(statement).first() is not None

    def remove(self, user_id: int, article_id: int) -> bool:
        statement = (
            delete(self.model)
            .where(self.model.user_id == user_id, self.model.article_id == article_id)
            .returning(self.model.article_id)
        )
        return self.session.execute(statement).first() is not None

    def has(self, user_id: int, article_id: int) -> bool:
        return self.session.get(self.model, (user_id, article_id)) is not None


class WorkLikeRepository(_PairRepository[WorkLike]):
    model = WorkLike

    def move_counter(self, article_id: int, step: int) -> None:
        self.session.execute(
            update(Article)
            .where(Article.id == article_id)
            .values(like_count=Article.like_count + step)
            .execution_options(synchronize_session=False)
        )

    def top_work(self, since: datetime, kinds: tuple[str, ...] | None = None) -> Article | None:
        """The published work with the most likes since `since`; if none was liked in that time,
        the one with the most likes ever (so the home page is never empty)."""
        recent = (
            select(Article)
            .join(WorkLike, WorkLike.article_id == Article.id)
            .where(
                Article.status == WORK_STATUS_PUBLISHED,
                owner_is_active(),
                WorkLike.created_at >= since,
            )
            .group_by(Article.id)
            .order_by(func.count().desc(), Article.id.desc())
            .limit(1)
        )
        ever = (
            select(Article)
            .where(
                Article.status == WORK_STATUS_PUBLISHED, owner_is_active(), Article.like_count > 0
            )
            .order_by(Article.like_count.desc(), Article.id.desc())
            .limit(1)
        )
        if kinds is not None:
            recent = recent.where(Article.kind.in_(kinds))
            ever = ever.where(Article.kind.in_(kinds))
        return self.session.scalars(recent).first() or self.session.scalars(ever).first()

    def top_creator(self, since: datetime) -> Author | None:
        """The creator whose published works got the most likes since `since` (else ever)."""
        base = (
            select(Author)
            .join(ArticleAuthor, ArticleAuthor.author_id == Author.id)
            .join(Article, Article.id == ArticleAuthor.article_id)
            .where(Article.status == WORK_STATUS_PUBLISHED, owner_is_active(), creator_is_active())
            .group_by(Author.id)
        )
        recent = (
            base.join(WorkLike, WorkLike.article_id == Article.id)
            .where(WorkLike.created_at >= since)
            .order_by(func.count().desc(), Author.id.desc())
            .limit(1)
        )
        ever = (
            base.having(func.sum(Article.like_count) > 0)
            .order_by(func.sum(Article.like_count).desc(), Author.id.desc())
            .limit(1)
        )
        return (
            self.session.scalars(recent).unique().first()
            or self.session.scalars(ever).unique().first()
        )


class WorkSaveRepository(_PairRepository[WorkSave]):
    model = WorkSave

    def saved_works(self, user_id: int, page: PageRequest) -> Page[Article]:
        """The member's saved works that are (still) published, last saved first."""
        query: Select[Any] = (
            select(Article)
            .join(WorkSave, WorkSave.article_id == Article.id)
            .where(
                WorkSave.user_id == user_id,
                Article.status == WORK_STATUS_PUBLISHED,
                owner_is_active(),
            )
            .order_by(WorkSave.created_at.desc(), Article.id.desc())
        )
        total = self.count(query)
        items = list(self.session.scalars(query.limit(page.limit).offset(page.offset)).unique())
        return Page(items, total, page.limit, page.offset)


class FollowRepository(SqlRepository[Follow]):
    model = Follow

    def add_if_new(self, user_id: int, author_id: int) -> bool:
        statement = (
            insert(Follow)
            .values(follower_user_id=user_id, author_id=author_id)
            .on_conflict_do_nothing()
            .returning(Follow.author_id)
        )
        return self.session.execute(statement).first() is not None

    def remove(self, user_id: int, author_id: int) -> bool:
        statement = (
            delete(Follow)
            .where(Follow.follower_user_id == user_id, Follow.author_id == author_id)
            .returning(Follow.author_id)
        )
        return self.session.execute(statement).first() is not None

    def followed_among(self, user_id: int, author_ids: list[int]) -> set[int]:
        if not author_ids:
            return set()
        query = select(Follow.author_id).where(
            Follow.follower_user_id == user_id, Follow.author_id.in_(author_ids)
        )
        return set(self.session.scalars(query))

    def followed(self, user_id: int) -> list[Author]:
        query = (
            select(Author)
            .join(Follow, Follow.author_id == Author.id)
            .where(Follow.follower_user_id == user_id)
            .order_by(Author.name)
        )
        return list(self.session.scalars(query).unique())


class NotificationRepository(SqlRepository[Notification]):
    model = Notification

    def exists_for(self, user_id: int, kind: str, actor: int, article_id: int | None) -> bool:
        query = select(Notification.id).where(
            Notification.user_id == user_id,
            Notification.type == kind,
            Notification.actor_user_id == actor,
            Notification.article_id.is_(None)
            if article_id is None
            else Notification.article_id == article_id,
        )
        return self.session.scalars(query.limit(1)).first() is not None
