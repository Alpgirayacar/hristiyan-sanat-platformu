"""Calling the backend as the signed-in member, with a silent token refresh.

The access token lives 15 minutes. A call that gets 401 refreshes once with the refresh token
(single use: the backend returns a new pair) and tries again. The caller then writes the new pair
into the member cookie, or drops the cookie when the refresh was refused (signed out).
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from fastapi import Request
from fastapi.responses import Response

from app.api_client import ApiClient, MemberAuthError
from app.member_session import MemberCookies, MemberSession


@dataclass(frozen=True, slots=True)
class MemberCall[T]:
    result: T | None
    # A new cookie value after a refresh; None = keep the cookie as it is.
    cookie: str | None = None
    signed_out: bool = False


class MemberGateway:
    def __init__(self, client: ApiClient, cookies: MemberCookies, secure: bool) -> None:
        self._client = client
        self._cookies = cookies
        self._secure = secure

    def session(self, request: Request) -> MemberSession | None:
        return self._cookies.read(request.cookies.get(MemberCookies.COOKIE_NAME))

    def run[T](self, request: Request, call: Callable[[str], T]) -> MemberCall[T]:
        session = self.session(request)
        if session is None:
            return MemberCall(None, signed_out=True)
        try:
            return MemberCall(call(session.access_token))
        except MemberAuthError:
            pass
        try:
            visitor = request.client.host if request.client else ""
            pair = self._client.refresh(session.refresh_token, visitor)
        except MemberAuthError:
            return MemberCall(None, signed_out=True)
        renewed = replace(session, access_token=pair.access_token, refresh_token=pair.refresh_token)
        try:
            result = call(renewed.access_token)
        except MemberAuthError:
            return MemberCall(None, signed_out=True)
        return MemberCall(result, cookie=self._cookies.issue(renewed))

    def apply(self, response: Response, outcome: MemberCall[object]) -> None:
        if outcome.cookie is not None:
            response.set_cookie(
                MemberCookies.COOKIE_NAME,
                outcome.cookie,
                max_age=MemberCookies.MAX_AGE_SECONDS,
                path="/",
                secure=self._secure,
                httponly=True,
                samesite="lax",
            )
        elif outcome.signed_out:
            response.delete_cookie(MemberCookies.COOKIE_NAME, path="/")
