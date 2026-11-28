"""Likes, saves and follows of signed-in members (spec 0005)."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentCaller, Services
from app.api.presenters import Presenter
from app.api.schemas.common import OutputModel, PageOut
from app.api.schemas.content import ArticleItem, AuthorOut
from app.core.pagination import MAX_LIMIT, PageRequest
from app.service.auth import Caller

router = APIRouter(tags=["social"])


class WorkStateOut(OutputModel):
    liked: bool
    saved: bool
    like_count: int
    following: list[str]


class DiscoverOut(OutputModel):
    favorite: ArticleItem | None
    top_creator: AuthorOut | None
    top_image: ArticleItem | None


class FollowOut(OutputModel):
    slug: str
    name: str
    following: bool


def _state(services: Services, caller: Caller, slug: str) -> WorkStateOut:
    state = services.social.state(caller, slug)
    return WorkStateOut(
        liked=state.liked, saved=state.saved, like_count=state.like_count, following=state.following
    )


@router.get("/discover", response_model=DiscoverOut)
def discover(services: Services, _: CurrentCaller) -> DiscoverOut:
    """The home page's picks (published works only)."""
    picks = services.social.discover()
    present = Presenter(services)
    return DiscoverOut(
        favorite=present.article_item(picks.favorite) if picks.favorite else None,
        top_creator=present.author(picks.top_creator) if picks.top_creator else None,
        top_image=present.article_item(picks.top_image) if picks.top_image else None,
    )


@router.put("/works/{slug}/like", response_model=WorkStateOut)
def like(slug: str, services: Services, caller: CurrentCaller) -> WorkStateOut:
    services.social.like(caller, slug)
    return _state(services, caller, slug)


@router.delete("/works/{slug}/like", response_model=WorkStateOut)
def unlike(slug: str, services: Services, caller: CurrentCaller) -> WorkStateOut:
    services.social.unlike(caller, slug)
    return _state(services, caller, slug)


@router.put("/works/{slug}/save", response_model=WorkStateOut)
def save(slug: str, services: Services, caller: CurrentCaller) -> WorkStateOut:
    services.social.save(caller, slug)
    return _state(services, caller, slug)


@router.delete("/works/{slug}/save", response_model=WorkStateOut)
def unsave(slug: str, services: Services, caller: CurrentCaller) -> WorkStateOut:
    services.social.unsave(caller, slug)
    return _state(services, caller, slug)


@router.get("/me/work-state/{slug}", response_model=WorkStateOut)
def work_state(slug: str, services: Services, caller: CurrentCaller) -> WorkStateOut:
    return _state(services, caller, slug)


@router.get("/me/saved", response_model=PageOut[ArticleItem])
def saved(
    services: Services,
    caller: CurrentCaller,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PageOut[ArticleItem]:
    page = services.social.saved(caller, PageRequest(limit, offset))
    present = Presenter(services)
    return PageOut[ArticleItem](
        items=[present.article_item(a) for a in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.put("/creators/{slug}/follow", response_model=FollowOut)
def follow(slug: str, services: Services, caller: CurrentCaller) -> FollowOut:
    creator = services.social.follow(caller, slug)
    return FollowOut(slug=creator.slug, name=creator.name, following=True)


@router.delete("/creators/{slug}/follow", response_model=FollowOut)
def unfollow(slug: str, services: Services, caller: CurrentCaller) -> FollowOut:
    creator = services.social.unfollow(caller, slug)
    return FollowOut(slug=creator.slug, name=creator.name, following=False)


@router.get("/me/following", response_model=list[FollowOut])
def following(services: Services, caller: CurrentCaller) -> list[FollowOut]:
    return [
        FollowOut(slug=a.slug, name=a.name, following=True)
        for a in services.social.following(caller)
    ]
