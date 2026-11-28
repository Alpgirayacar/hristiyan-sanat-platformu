"""FastAPI dependencies shared by every router.

`Services`: the request's ServiceRegistry (one unit of work per request, closed afterwards).
`CurrentCaller`: who is calling, already checked against the permission table by the guard.
"""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, Request

from app.api.permissions import RATE_LIMITED, minimum_kind, relative
from app.core.errors import AuthenticationError, PermissionDeniedError, TooManyRequestsError
from app.core.rate_limit import RateLimiter
from app.service.auth import ANONYMOUS, EDITOR, Caller
from app.service.registry import ServiceContainer, ServiceRegistry


def get_services(request: Request) -> Iterator[ServiceRegistry]:
    container: ServiceContainer = request.app.state.container
    with container.scope() as services:
        yield services


Services = Annotated[ServiceRegistry, Depends(get_services)]


def authorize(
    request: Request,
    services: Services,
    authorization: Annotated[str | None, Header(include_in_schema=False)] = None,
    x_api_key: Annotated[str | None, Header(include_in_schema=False)] = None,
    x_client_address: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> Caller:
    """The guard in front of every /api/v1 endpoint: identify the caller, check the table."""
    route = request.scope.get("route")
    path = str(getattr(route, "path", request.url.path))
    if relative(path) in RATE_LIMITED:
        limiter: RateLimiter = request.app.state.auth_rate_limiter
        key = client_address(request)
        # The site signs members in and refreshes their tokens from its own server, so every
        # member would share the site's one address. It names the visitor instead; that name is
        # believed only next to the site's key (anyone else could invent addresses).
        visitor = _visitor_address(x_client_address)
        if visitor is not None and services.auth.is_site_key(x_api_key):
            key = f"site-visitor:{visitor}"
        if not limiter.hit(key):
            raise TooManyRequestsError("too_many_requests")
    method = "GET" if request.method == "HEAD" else request.method
    needed = minimum_kind(method, path)
    try:
        caller = services.auth.identify(authorization, x_api_key)
    except AuthenticationError:
        # A public endpoint (sign-in, refresh) must work even when an expired token is still sent.
        if needed != ANONYMOUS:
            raise
        caller = Caller(ANONYMOUS)
    request.state.caller = caller
    if not caller.at_least(needed):
        if caller.kind == ANONYMOUS:
            raise AuthenticationError("auth_required")
        raise PermissionDeniedError("forbidden_role")
    if method in WRITE_METHODS and caller.is_person and not caller.at_least(EDITOR):
        # Members and creators: a script holding one token cannot flood likes or uploads.
        writes: RateLimiter = request.app.state.member_write_limiter
        if not writes.hit(f"user:{caller.user_id}"):
            raise TooManyRequestsError("too_many_requests")
    return caller


WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_VISITOR_MAX_LENGTH = 64
_VISITOR_CHARS = frozenset("0123456789abcdefABCDEF.:")


def _visitor_address(value: str | None) -> str | None:
    """An IPv4/IPv6 address as text, or None (anything else is ignored, never trusted)."""
    if not value:
        return None
    value = value.strip()
    if not value or len(value) > _VISITOR_MAX_LENGTH or not set(value) <= _VISITOR_CHARS:
        return None
    return value


CurrentCaller = Annotated[Caller, Depends(authorize)]


def client_address(request: Request) -> str:
    """The client's address as uvicorn saw it (behind the proxy: from X-Forwarded-For)."""
    return request.client.host if request.client else "unknown"
