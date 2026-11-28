"""The site's only way to reach data: HTTP calls to the backend API (/api/v1) with X-Api-Key.

The backend returns published content only to the site's key. This client additionally refuses
to build any URL from a slug that is not in the backend's slug format, so a crafted address such
as "/articles/.." can never be turned into a request for another API path.
"""

import logging
import re
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.models import (
    AnalyticsEvent,
    ArticleDetail,
    ArticlePage,
    Category,
    DevAccount,
    Discover,
    Me,
    Redirect,
    Tag,
    TokenPair,
    WorkState,
)

logger = logging.getLogger("site.api")

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SLUG_MAX_LENGTH = 200
SEARCH_MAX_LENGTH = 100
REDIRECT_PATH_MAX_LENGTH = 500


class ApiUnavailableError(Exception):
    """The API could not be reached or answered something the site cannot use."""


class NotFoundError(Exception):
    """No published item with that key (unknown, not published, or an invalid slug)."""


class MemberAuthError(Exception):
    """The backend answered 401 to a member call: the access (or refresh) token is not valid."""


class ContactRejectedError(Exception):
    """The API refused the contact message; `code` says why (captcha_failed, ...)."""

    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


class ApplicationRejectedError(ContactRejectedError):
    """The API refused the creator application; `code` says why (account_exists, ...)."""


class ApiClient:
    """Typed access to the backend. One instance per application; safe to share across threads."""

    V1 = "/api/v1"
    ARTICLES = f"{V1}/articles"
    CATEGORIES = f"{V1}/categories"
    TAGS = f"{V1}/tags"
    REDIRECT_RESOLVE = f"{V1}/redirects/resolve"
    CONTACT_MESSAGES = f"{V1}/contact-messages"
    CREATOR_APPLICATIONS = f"{V1}/creator-applications"
    ANALYTICS_EVENTS = f"{V1}/analytics/events"
    DEV_ACCOUNTS = f"{V1}/auth/dev-accounts"
    DEV_LOGIN = f"{V1}/auth/dev-login"
    ME = f"{V1}/auth/me"
    LOGOUT = f"{V1}/auth/logout"
    REFRESH = f"{V1}/auth/refresh"
    WORKS = f"{V1}/works"
    CREATORS = f"{V1}/creators"
    WORK_STATE = f"{V1}/me/work-state"
    SAVED = f"{V1}/me/saved"
    REACTIONS = frozenset({"like", "save"})
    DISCOVER = f"{V1}/discover"
    MAX_LIMIT = 100

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float = 5.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"X-Api-Key": api_key, "Accept": "application/json"},
            timeout=httpx.Timeout(timeout, connect=min(timeout, 3.0)),
            transport=transport,
            follow_redirects=False,
        )

    def close(self) -> None:
        self._http.close()

    # --- reads ---------------------------------------------------------------------------

    def articles(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        category: str | None = None,
        tag: str | None = None,
        search: str | None = None,
        kind: str | None = None,
    ) -> ArticlePage:
        params: dict[str, str | int] = {
            "limit": max(1, min(limit, self.MAX_LIMIT)),
            "offset": max(0, offset),
            "sort": "published",
        }
        if category is not None:
            params["category"] = self.checked_slug(category)
        if tag is not None:
            params["tag"] = self.checked_slug(tag)
        if search:
            params["search"] = search[:SEARCH_MAX_LENGTH]
        if kind is not None:
            params["kind"] = self.checked_slug(kind)
        return self._parse(ArticlePage, self._get(self.ARTICLES, params))

    def article(self, slug: str) -> ArticleDetail:
        return self._parse(ArticleDetail, self._get(f"{self.ARTICLES}/{self.checked_slug(slug)}"))

    def category(self, slug: str) -> Category:
        return self._parse(Category, self._get(f"{self.CATEGORIES}/{self.checked_slug(slug)}"))

    def tag(self, slug: str) -> Tag:
        return self._parse(Tag, self._get(f"{self.TAGS}/{self.checked_slug(slug)}"))

    def resolve_redirect(self, path: str) -> Redirect | None:
        """The redirect stored for an old site path, or None."""
        if not path.startswith("/") or len(path) > REDIRECT_PATH_MAX_LENGTH:
            return None
        try:
            return self._parse(Redirect, self._get(self.REDIRECT_RESOLVE, {"path": path}))
        except NotFoundError:
            return None

    # --- writes --------------------------------------------------------------------------

    def count_view(self, slug: str, visitor_hash: str) -> None:
        path = f"{self.ARTICLES}/{self.checked_slug(slug)}/views"
        self._post(path, {"visitor_hash": visitor_hash})

    def send_contact(
        self,
        *,
        name: str,
        email: str,
        subject: str,
        body: str,
        captcha_token: str,
        remote_ip: str | None,
    ) -> None:
        payload = {
            "name": name,
            "email": email,
            "subject": subject,
            "body": body,
            "captcha_token": captcha_token,
            "remote_ip": remote_ip,
        }
        response = self._send("POST", self.CONTACT_MESSAGES, json=payload)
        if 400 <= response.status_code < 500:
            raise ContactRejectedError(response.status_code, self._code(response))
        self._check(response)

    def send_creator_application(
        self, form: dict[str, object], *, captcha_token: str, remote_ip: str | None
    ) -> None:
        payload = form | {"captcha_token": captcha_token, "remote_ip": remote_ip}
        response = self._send("POST", self.CREATOR_APPLICATIONS, json=payload)
        if 400 <= response.status_code < 500:
            raise ApplicationRejectedError(response.status_code, self._code(response))
        self._check(response)

    # --- members (local dev login for now; Google and Apple come later) --------------------

    def dev_accounts(self) -> list[DevAccount]:
        data = self._get(self.DEV_ACCOUNTS)
        return [self._parse(DevAccount, item) for item in data]

    def dev_login(self, email: str, visitor: str = "") -> TokenPair:
        response = self._send(
            "POST",
            self.DEV_LOGIN,
            json={"client": "site", "email": email},
            headers=self._visitor(visitor),
        )
        self._check(response)
        return self._parse(TokenPair, self._json(response))

    def me(self, access_token: str) -> Me:
        response = self._send("GET", self.ME, headers={"Authorization": f"Bearer {access_token}"})
        self._check(response)
        return self._parse(Me, self._json(response))

    def logout(self, refresh_token: str, visitor: str = "") -> None:
        response = self._send(
            "POST",
            self.LOGOUT,
            json={"refresh_token": refresh_token},
            headers=self._visitor(visitor),
        )
        self._check(response)

    def discover(self) -> Discover:
        return self._parse(Discover, self._get(self.DISCOVER))

    def refresh(self, refresh_token: str, visitor: str = "") -> TokenPair:
        response = self._send(
            "POST",
            self.REFRESH,
            json={"refresh_token": refresh_token},
            headers=self._visitor(visitor),
        )
        if response.status_code in (401, 403):
            raise MemberAuthError("refresh refused")
        self._check(response)
        return self._parse(TokenPair, self._json(response))

    def work_state(self, access_token: str, slug: str) -> WorkState:
        path = f"{self.WORK_STATE}/{self.checked_slug(slug)}"
        return self._parse(WorkState, self._member("GET", path, access_token))

    def react(self, access_token: str, slug: str, reaction: str, on: bool) -> WorkState:
        if reaction not in self.REACTIONS:
            raise ValueError(reaction)
        path = f"{self.WORKS}/{self.checked_slug(slug)}/{reaction}"
        return self._parse(WorkState, self._member("PUT" if on else "DELETE", path, access_token))

    def follow(self, access_token: str, creator_slug: str, on: bool) -> None:
        path = f"{self.CREATORS}/{self.checked_slug(creator_slug)}/follow"
        self._member("PUT" if on else "DELETE", path, access_token)

    def saved(self, access_token: str, *, limit: int = 20, offset: int = 0) -> ArticlePage:
        params = {"limit": max(1, min(limit, self.MAX_LIMIT)), "offset": max(0, offset)}
        return self._parse(
            ArticlePage, self._member("GET", self.SAVED, access_token, params=params)
        )

    @staticmethod
    def _visitor(address: str) -> dict[str, str]:
        """The visitor's address for the backend's sign-in limit (believed only with our key)."""
        return {"X-Client-Address": address} if address else {}

    def _member(self, method: str, path: str, access_token: str, **kwargs: Any) -> Any:
        headers = {"Authorization": f"Bearer {access_token}"}
        response = self._send(method, path, headers=headers, **kwargs)
        if response.status_code == 401:
            raise MemberAuthError(path)
        self._check(response)
        return self._json(response)

    def send_events(self, events: list[AnalyticsEvent]) -> None:
        self._post(self.ANALYTICS_EVENTS, {"events": [e.model_dump(mode="json") for e in events]})

    # --- plumbing ------------------------------------------------------------------------

    @staticmethod
    def is_slug(value: str) -> bool:
        return len(value) <= SLUG_MAX_LENGTH and SLUG_PATTERN.fullmatch(value) is not None

    @classmethod
    def checked_slug(cls, value: str) -> str:
        if not cls.is_slug(value):
            raise NotFoundError("invalid slug")
        return value

    def _get(self, path: str, params: dict[str, str | int] | None = None) -> Any:
        response = self._send("GET", path, params=params)
        self._check(response)
        return self._json(response)

    def _post(self, path: str, payload: dict[str, Any]) -> None:
        self._check(self._send("POST", path, json=payload))

    def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            logger.warning("API %s %s failed: %s", method, path, type(exc).__name__)
            raise ApiUnavailableError(type(exc).__name__) from exc

    @staticmethod
    def _check(response: httpx.Response) -> None:
        if response.status_code == 404:
            raise NotFoundError(response.request.url.path)
        if not response.is_success:
            logger.warning(
                "API %s %s answered %s",
                response.request.method,
                response.request.url.path,
                response.status_code,
            )
            raise ApiUnavailableError(f"status {response.status_code}")

    @staticmethod
    def _json(response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise ApiUnavailableError("invalid JSON") from exc

    @staticmethod
    def _code(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            return "rejected"
        code = body.get("code") if isinstance(body, dict) else None
        return code if isinstance(code, str) else "rejected"

    @staticmethod
    def _parse[M: BaseModel](model: type[M], data: Any) -> M:
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            raise ApiUnavailableError(f"unexpected {model.__name__}") from exc
