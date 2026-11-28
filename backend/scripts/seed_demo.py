"""Demo data for local work and demos: the accounts the sign-in buttons offer, creator profiles,
topics, sample works, a few likes and follows. Local only; running it again adds nothing twice.

    docker compose exec backend python -m scripts.seed_demo

The content lives in scripts/demo_data.json (its text is Turkish; Python files stay ASCII). Every
account uses the @demo.example.com domain: the only addresses the local dev login accepts.

A published hymn needs its audio (database rule), so demo hymns get a silent 90-second MP3 and a
generated cover. A demo hymn that exists without audio is repaired the same way.
"""

import io
import json
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw
from sqlalchemy import select

from app.container import build_container
from app.core.clock import Clock
from app.core.config import load_settings
from app.models.content import (
    KIND_HYMN,
    WORK_STATUS_PUBLISHED,
    Article,
    ArticleAuthor,
    Author,
    Category,
    CreatorField,
)
from app.models.social import Follow, WorkLike
from app.models.users import User
from app.repositories.unit_of_work import UnitOfWork
from app.service.auth import DEMO_DOMAIN
from app.service.files.service import FileService

DATA = Path(__file__).with_name("demo_data.json")


def demo_mp3(seconds: int = 90) -> bytes:
    """Silent MPEG-1 Layer III frames (128 kbit/s, 44.1 kHz, about 38 frames a second)."""
    frame = bytes([0xFF, 0xFB, 0x90, 0x64]) + bytes(413)
    return frame * (seconds * 38)


def demo_cover(size: int = 800) -> bytes:
    """A coral-to-purple square (the site's colours) as JPEG."""
    image = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(image)
    for x in range(size):
        t = x / (size - 1)
        colour = (int(255 + (142 - 255) * t), int(90 + (77 - 90) * t), int(95 + (255 - 95) * t))
        draw.line([(x, 0), (x, size)], fill=colour)
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=85)
    return out.getvalue()


class DemoSeeder:
    def __init__(self, uow: UnitOfWork, clock: Clock, files: FileService) -> None:
        self._files = files
        self._uow = uow
        self._session = uow.session
        self._now = clock.now()
        self.added: dict[str, int] = {}

    def run(self, data: dict[str, Any]) -> None:
        users = {item["email"]: self._user(item) for item in data["users"]}
        creators = {item["slug"]: self._creator(item, users) for item in data["creators"]}
        by_owner = {author.user_id: author for author in creators.values()}
        topics = {item["slug"]: self._topic(item) for item in data["topics"]}
        self._session.flush()
        works = {item["slug"]: self._work(item, users, by_owner, topics) for item in data["works"]}
        self._session.flush()
        for item in data["likes"]:
            self._like(users[item["email"]], works[item["work"]])
        for item in data["follows"]:
            self._follow(users[item["email"]], creators[item["creator"]])
        self._uow.commit()

    def _count(self, what: str) -> None:
        self.added[what] = self.added.get(what, 0) + 1

    def _user(self, item: dict[str, Any]) -> User:
        email = item["email"]
        if not email.endswith(DEMO_DOMAIN):
            raise SystemExit(f"refused: {email} is not a demo address")
        user = self._uow.users.by_email(email)
        if user is None:
            user = self._uow.users.add(User(email=email, name=item["name"], role=item["role"]))
            self._count("users")
        return user

    def _creator(self, item: dict[str, Any], users: dict[str, User]) -> Author:
        user = users[item["email"]]
        self._session.flush()
        author = self._session.scalars(select(Author).where(Author.slug == item["slug"])).first()
        if author is None:
            author = Author(
                slug=item["slug"],
                name=user.name,
                title=item["headline"],
                headline=item["headline"],
                bio=item["bio"],
                user_id=user.id,
                is_trusted=item["trusted"],
                field_links=[CreatorField(field=field) for field in item["fields"]],
            )
            self._session.add(author)
            self._count("creators")
        return author

    def _topic(self, item: dict[str, Any]) -> Category:
        topic = self._session.scalars(select(Category).where(Category.slug == item["slug"])).first()
        if topic is None:
            topic = Category(slug=item["slug"], name=item["name"])
            self._session.add(topic)
            self._count("topics")
        return topic

    def _work(
        self,
        item: dict[str, Any],
        users: dict[str, User],
        creators: dict[int | None, Author],
        topics: dict[str, Category],
    ) -> Article:
        work = self._session.scalars(select(Article).where(Article.slug == item["slug"])).first()
        owner = users[item["creator"]]
        published = item["status"] == WORK_STATUS_PUBLISHED
        if work is not None:
            if work.kind == KIND_HYMN and work.audio_file_id is None:
                self._give_sound(work, owner)
                work.status = item["status"]
                work.published_at = work.published_at or (self._now if published else None)
                self._count("hymns repaired")
            return work
        work = Article(
            slug=item["slug"],
            title=item["title"],
            summary=item["summary"],
            body_html=item["body_html"],
            lyrics_html=item.get("lyrics_html", ""),
            kind=item["kind"],
            status=item["status"],
            category_id=topics[item["topic"]].id if item["topic"] else None,
            owner_user_id=owner.id,
            rights_declared_at=self._now,
            published_at=self._now if published else None,
            author_links=[ArticleAuthor(author_id=creators[owner.id].id, position=0)],
        )
        if work.kind == KIND_HYMN:
            self._give_sound(work, owner)
        self._session.add(work)
        self._count("works")
        return work

    def _give_sound(self, work: Article, owner: User) -> None:
        """A silent MP3 and a cover, uploaded like any creator's files."""
        audio = self._files.upload("audio", demo_mp3(), f"{work.slug}.mp3", owner.email, owner.id)
        cover = self._files.upload("image", demo_cover(), f"{work.slug}.jpg", owner.email, owner.id)
        work.audio_file_id = audio.id
        work.cover_file_id = cover.id

    def _like(self, user: User, work: Article) -> None:
        if self._session.get(WorkLike, (user.id, work.id)) is None:
            self._session.add(WorkLike(user_id=user.id, article_id=work.id))
            work.like_count += 1
            self._count("likes")

    def _follow(self, user: User, creator: Author) -> None:
        if self._session.get(Follow, (user.id, creator.id)) is None:
            self._session.add(Follow(follower_user_id=user.id, author_id=creator.id))
            self._count("follows")


def main() -> int:
    settings = load_settings()
    if settings.environment != "local":
        print(f"refused: demo data is local only (ENVIRONMENT={settings.environment})")
        return 1
    data = json.loads(DATA.read_text(encoding="utf-8"))
    container = build_container(settings)
    try:
        with container.scope() as services:
            seeder = DemoSeeder(services.uow, Clock(), services.files)
            seeder.run(data)
    finally:
        container.close()
    added = ", ".join(f"{count} {what}" for what, count in seeder.added.items()) or "nothing new"
    print(f"demo data: {added}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
