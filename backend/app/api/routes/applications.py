"""/api/v1/creator-applications: the site's sign-up form and the admins' decisions (spec 0008)."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentCaller, Services
from app.api.schemas.applications import ApplicationIn, ApplicationOut, ApplicationRejectIn
from app.api.schemas.common import PageOut
from app.core.pagination import MAX_LIMIT, PageRequest
from app.service.applications import ApplicationInput

router = APIRouter(tags=["creator applications"])

Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
Offset = Annotated[int, Query(ge=0)]


@router.post("/creator-applications", status_code=201)
def submit_application(body: ApplicationIn, services: Services, _: CurrentCaller) -> dict[str, int]:
    data = ApplicationInput(**body.model_dump(exclude={"remote_ip"}) | {"email": str(body.email)})
    return {"id": services.applications.submit(data, body.remote_ip).id}


@router.get("/creator-applications", response_model=PageOut[ApplicationOut])
def list_applications(
    services: Services,
    _: CurrentCaller,
    status: Annotated[str | None, Query(pattern="^(pending|approved|rejected)$")] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> PageOut[ApplicationOut]:
    page = services.applications.search(status, PageRequest(limit, offset))
    return PageOut[ApplicationOut](
        items=[ApplicationOut.model_validate(a) for a in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/creator-applications/{application_id}", response_model=ApplicationOut)
def get_application(application_id: int, services: Services, _: CurrentCaller) -> ApplicationOut:
    return ApplicationOut.model_validate(services.applications.get(application_id))


@router.post("/creator-applications/{application_id}/approve", response_model=ApplicationOut)
def approve_application(
    application_id: int, services: Services, caller: CurrentCaller
) -> ApplicationOut:
    return ApplicationOut.model_validate(services.applications.approve(caller, application_id))


@router.post("/creator-applications/{application_id}/reject", response_model=ApplicationOut)
def reject_application(
    application_id: int, body: ApplicationRejectIn, services: Services, caller: CurrentCaller
) -> ApplicationOut:
    return ApplicationOut.model_validate(
        services.applications.reject(caller, application_id, body.note)
    )
