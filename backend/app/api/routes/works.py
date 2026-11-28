"""A creator's own profile and works (/me/...) and the moderation queue (spec 0004)."""

from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentCaller, Services
from app.api.presenters import Presenter
from app.api.schemas.common import PageOut
from app.api.schemas.content import ArticleDetail, ArticleItem
from app.api.schemas.works import (
    CreatorMarkIn,
    CreatorMarkOut,
    CreatorOut,
    CreatorUpdate,
    RejectIn,
    SubmitIn,
    WorkIn,
    WorkUpdate,
)
from app.core.pagination import MAX_LIMIT, PageRequest
from app.service.auth import Caller
from app.service.works import ProfileInput, WorkInput

router = APIRouter(tags=["works"])

Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
Offset = Annotated[int, Query(ge=0)]


def _creator(services: Services, caller: Caller) -> CreatorOut:
    author = services.works.profile(caller)
    user = services.users.get(caller.user_id or 0)
    return CreatorOut(
        slug=author.slug,
        name=author.name,
        headline=author.headline,
        bio=author.bio,
        fields=author.fields,
        is_trusted=author.is_trusted,
        allowed_kinds=services.works.allowed_kinds(caller),
        email=user.email,
        full_name=user.name,
        pastor_name=author.pastor_name,
        birth_date=author.birth_date,
        city=author.city,
        special_data_consent=author.special_data_consent_at is not None,
    )


def _page(services: Services, page: Any) -> PageOut[ArticleItem]:
    present = Presenter(services)
    return PageOut[ArticleItem](
        items=[present.article_item(a) for a in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/me/creator", response_model=CreatorOut)
def my_creator(services: Services, caller: CurrentCaller) -> CreatorOut:
    """The caller's creator profile (made on first use) and the kinds they may upload."""
    return _creator(services, caller)


@router.put("/me/creator", response_model=CreatorOut)
def update_my_creator(body: CreatorUpdate, services: Services, caller: CurrentCaller) -> CreatorOut:
    services.works.update_profile(caller, ProfileInput(**body.model_dump()))
    return _creator(services, caller)


@router.get("/me/works", response_model=PageOut[ArticleItem])
def my_works(
    services: Services, caller: CurrentCaller, limit: Limit = 50, offset: Offset = 0
) -> PageOut[ArticleItem]:
    return _page(services, services.works.mine(caller, PageRequest(limit, offset)))


@router.post("/me/works", response_model=ArticleDetail, status_code=201)
def create_my_work(body: WorkIn, services: Services, caller: CurrentCaller) -> ArticleDetail:
    work = services.works.create(caller, WorkInput(**body.model_dump()))
    return Presenter(services).article_detail(work)


@router.get("/me/works/{slug}", response_model=ArticleDetail)
def my_work(slug: str, services: Services, caller: CurrentCaller) -> ArticleDetail:
    return Presenter(services).article_detail(services.works.get_own(caller, slug))


@router.patch("/me/works/{slug}", response_model=ArticleDetail)
def update_my_work(
    slug: str, body: WorkUpdate, services: Services, caller: CurrentCaller
) -> ArticleDetail:
    work = services.works.update(caller, slug, body.model_dump(exclude_unset=True))
    return Presenter(services).article_detail(work)


@router.delete("/me/works/{slug}", status_code=204)
def delete_my_work(slug: str, services: Services, caller: CurrentCaller) -> Response:
    services.works.delete(caller, slug)
    return Response(status_code=204)


@router.post("/me/works/{slug}/submit", response_model=ArticleDetail)
def submit_my_work(
    slug: str, body: SubmitIn, services: Services, caller: CurrentCaller
) -> ArticleDetail:
    work = services.works.submit(caller, slug, body.rights_declared)
    return Presenter(services).article_detail(work)


@router.get("/moderation/works", response_model=PageOut[ArticleItem])
def moderation_queue(
    services: Services, _: CurrentCaller, limit: Limit = 50, offset: Offset = 0
) -> PageOut[ArticleItem]:
    return _page(services, services.works.queue(PageRequest(limit, offset)))


@router.post("/moderation/works/{slug}/approve", response_model=ArticleDetail)
def approve_work(slug: str, services: Services, caller: CurrentCaller) -> ArticleDetail:
    return Presenter(services).article_detail(services.works.approve(caller, slug))


@router.post("/moderation/works/{slug}/reject", response_model=ArticleDetail)
def reject_work(
    slug: str, body: RejectIn, services: Services, caller: CurrentCaller
) -> ArticleDetail:
    return Presenter(services).article_detail(services.works.reject(caller, slug, body.note))


@router.patch("/moderation/creators/{slug}", response_model=CreatorMarkOut)
def mark_creator(
    slug: str, body: CreatorMarkIn, services: Services, _: CurrentCaller
) -> CreatorMarkOut:
    author = services.works.mark_creator(slug, body.is_trusted, body.is_featured)
    return CreatorMarkOut(
        slug=author.slug,
        name=author.name,
        is_trusted=author.is_trusted,
        is_featured=author.is_featured,
    )
