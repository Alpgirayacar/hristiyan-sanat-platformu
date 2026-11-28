"""The public pages. Every path comes from app.paths; every visible text from the templates."""

import json
import logging
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any, ClassVar

from fastapi import APIRouter, BackgroundTasks, Form, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response

from app.api_client import (
    SEARCH_MAX_LENGTH,
    ApiClient,
    ApiUnavailableError,
    ApplicationRejectedError,
    ContactRejectedError,
    NotFoundError,
)
from app.clicks import ClickFilter
from app.config import Settings
from app.csrf import CsrfTokens
from app.insights import InsightsBuffer
from app.member_session import MemberCookies, MemberSession
from app.members import MemberCall, MemberGateway
from app.models import ArticlePage, Discover
from app.paths import Paths
from app.seo import RobotsTxt, SitemapBuilder
from app.views import PageRenderer
from app.visitors import VisitorHasher

logger = logging.getLogger("site.pages")

PageNumber = Annotated[int, Query(ge=1, le=10_000)]
FormText = Annotated[str, Form(max_length=10_000)]
# The work kinds the list can be filtered by, in menu order (Turkish names in _names.html).
WORK_KINDS = (
    "poem",
    "hymn",
    "prayer",
    "story",
    "testimony",
    "article",
    "prose",
    "cartoon",
    "artwork",
)


@dataclass(frozen=True, slots=True)
class Pager:
    page: int
    pages: int
    total: int

    @classmethod
    def of(cls, result: ArticlePage, page: int, size: int) -> Pager:
        pages = max(1, -(-result.total // size))
        return cls(page=page, pages=pages, total=result.total)

    @property
    def previous(self) -> int | None:
        return self.page - 1 if self.page > 1 else None

    @property
    def next(self) -> int | None:
        return self.page + 1 if self.page < self.pages else None


class ContactForm:
    """The contact form's fields, checked lightly here; the backend checks them fully."""

    LIMITS: ClassVar[dict[str, int]] = {"name": 200, "email": 254, "subject": 200, "body": 5000}

    def __init__(self, name: str, email: str, subject: str, body: str) -> None:
        self.name = name.strip()
        self.email = email.strip()
        self.subject = subject.strip()
        self.body = body.strip()

    def values(self) -> dict[str, str]:
        return {"name": self.name, "email": self.email, "subject": self.subject, "body": self.body}

    def is_valid(self) -> bool:
        values = self.values()
        if not (self.name and self.email and self.body) or "@" not in self.email:
            return False
        return all(len(values[field]) <= limit for field, limit in self.LIMITS.items())


class SignupForm:
    """The creator sign-up form (spec 0008), checked lightly here; the backend checks it fully."""

    FIELDS = ("writer", "poet", "storyteller", "musician", "illustrator", "witness")
    TEXT_LIMITS: ClassVar[dict[str, int]] = {
        "display_name": 200,
        "email": 254,
        "full_name": 200,
        "pastor_name": 200,
        "city": 100,
        "bio": 5000,
    }

    def __init__(self, text: dict[str, str], fields: list[str], boxes: set[str]) -> None:
        self.text = {name: text.get(name, "").strip() for name in self.TEXT_LIMITS}
        self.birth_date = text.get("birth_date", "").strip()
        self.fields = [field for field in self.FIELDS if field in fields]
        self.special_data_consent = "special_data_consent" in boxes
        self.accuracy_confirmed = "accuracy_confirmed" in boxes

    def values(self) -> dict[str, Any]:
        """What the template shows again after an error."""
        return self.text | {
            "birth_date": self.birth_date,
            "fields": self.fields,
            "special_data_consent": self.special_data_consent,
        }

    def problem(self) -> str | None:
        """The first thing the backend would refuse, as its error code; None when it looks fine."""
        if not self.text["display_name"] or "@" not in self.text["email"]:
            return "invalid"
        if any(len(self.text[name]) > limit for name, limit in self.TEXT_LIMITS.items()):
            return "invalid"
        if not self.fields:
            return "fields_invalid"
        if self.text["pastor_name"] and not self.special_data_consent:
            return "special_data_consent_required"
        if self.birth_date and self._birth() is None:
            return "birth_date_invalid"
        if not self.accuracy_confirmed:
            return "accuracy_confirmation_required"
        return None

    def payload(self) -> dict[str, object]:
        birth = self._birth()
        return self.text | {
            "fields": self.fields,
            "special_data_consent": self.special_data_consent,
            "accuracy_confirmed": self.accuracy_confirmed,
            "birth_date": birth.isoformat() if birth else None,
        }

    def _birth(self) -> date | None:
        try:
            return date.fromisoformat(self.birth_date) if self.birth_date else None
        except ValueError:
            return None


class SitePages:
    HOME_SIZE = 10
    LIST_SIZE = 20
    BEACON_MAX_BYTES = 2048

    def __init__(
        self,
        *,
        settings: Settings,
        client: ApiClient,
        renderer: PageRenderer,
        insights: InsightsBuffer,
        hasher: VisitorHasher,
        csrf: CsrfTokens,
        members: MemberCookies,
        clicks: ClickFilter | None = None,
    ) -> None:
        self._settings = settings
        self._client = client
        self._renderer = renderer
        self._insights = insights
        self._hasher = hasher
        self._csrf = csrf
        self._members = members
        self._gateway = MemberGateway(client, members, settings.secure_cookies)
        self._clicks = clicks or ClickFilter()
        self._robots = RobotsTxt(settings.public_base)
        self._sitemap = SitemapBuilder(client, settings.public_base)

    def router(self) -> APIRouter:
        router = APIRouter()
        router.add_api_route(Paths.HOME, self.home, methods=["GET"], response_class=HTMLResponse)
        router.add_api_route(
            Paths.ARTICLES, self.articles, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(
            Paths.ARTICLE, self.article, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(
            Paths.CATEGORY, self.category, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(Paths.TAG, self.tag, methods=["GET"], response_class=HTMLResponse)
        router.add_api_route(
            Paths.SEARCH, self.search, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(
            Paths.CONTACT, self.contact_form, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(
            Paths.CONTACT, self.contact_submit, methods=["POST"], response_class=HTMLResponse
        )
        router.add_api_route(
            Paths.CREATOR_SIGNUP, self.signup_form, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(
            Paths.CREATOR_SIGNUP, self.signup_submit, methods=["POST"], response_class=HTMLResponse
        )
        router.add_api_route(
            Paths.PRIVACY, self.privacy, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(
            Paths.LOGIN, self.login_page, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(
            Paths.LOGIN_ACCOUNTS, self.login_accounts, methods=["GET"], response_class=HTMLResponse
        )
        router.add_api_route(Paths.LOGIN_ACCOUNTS, self.login_submit, methods=["POST"])
        router.add_api_route(Paths.LOGOUT, self.logout, methods=["POST"])
        router.add_api_route(Paths.SAVED, self.saved, methods=["GET"], response_class=HTMLResponse)
        router.add_api_route(Paths.ARTICLE_LIKE, self.like, methods=["POST"])
        router.add_api_route(Paths.ARTICLE_SAVE, self.save, methods=["POST"])
        router.add_api_route(Paths.CREATOR_FOLLOW, self.follow, methods=["POST"])
        router.add_api_route(Paths.BEACON, self.beacon, methods=["POST"])
        router.add_api_route(Paths.HEALTH, self.health, methods=["GET"])
        router.add_api_route(Paths.ROBOTS, self.robots, methods=["GET"])
        router.add_api_route(Paths.SITEMAP, self.sitemap, methods=["GET"])
        return router

    # --- content pages -------------------------------------------------------------------

    def home(self, request: Request) -> HTMLResponse:
        latest = self._client.articles(limit=self.HOME_SIZE)
        context = {
            "articles": latest.items,
            "picks": self._picks(),
            "kinds": WORK_KINDS,
            "kind": "",
        }
        return self._renderer.page(request, "home.html", context)

    def articles(
        self,
        request: Request,
        page: PageNumber = 1,
        kind: Annotated[str, Query(max_length=20)] = "",
    ) -> HTMLResponse:
        kind = kind if kind in WORK_KINDS else ""
        result = self._page_of(page, kind=kind or None)
        context = {
            "articles": result.items,
            "pager": Pager.of(result, page, self.LIST_SIZE),
            "pager_query": f"kind={kind}&" if kind else "",
            "kinds": WORK_KINDS,
            "kind": kind,
            "picks": self._picks(),
        }
        return self._renderer.page(request, "articles.html", context)

    def _picks(self) -> Discover | None:
        """The week's picks; the page still renders without them if the call fails."""
        try:
            return self._client.discover()
        except ApiUnavailableError:
            return None

    def article(self, request: Request, slug: str, background: BackgroundTasks) -> HTMLResponse:
        article = self._client.article(slug)  # an invalid slug raises NotFoundError, no call
        visitor = self._hasher.hash(self._ip(request), request.headers.get("user-agent", ""))
        background.add_task(self._count_view, article.slug, visitor)
        if self._gateway.session(request) is None:
            return self._renderer.page(request, "article.html", {"article": article})
        outcome = self._gateway.run(request, lambda token: self._client.work_state(token, slug))
        context = {"article": article, "state": outcome.result}
        response = self._renderer.page(request, "article.html", context)
        response.headers["cache-control"] = "no-store"
        self._gateway.apply(response, outcome)
        return response

    # --- members: like, save, follow, saved works (spec 0005) ----------------------------

    def like(
        self, request: Request, slug: str, member_token: FormText = "", on: FormText = "1"
    ) -> Response:
        return self._react(request, slug, "like", member_token, on == "1")

    def save(
        self, request: Request, slug: str, member_token: FormText = "", on: FormText = "1"
    ) -> Response:
        return self._react(request, slug, "save", member_token, on == "1")

    def follow(
        self,
        request: Request,
        slug: str,
        member_token: FormText = "",
        on: FormText = "1",
        back: FormText = "",
    ) -> Response:
        if not self._member_post_allowed(request, member_token):
            return self._renderer.error(request, 403)
        outcome = self._gateway.run(
            request, lambda token: self._client.follow(token, slug, on == "1")
        )
        target = Paths.article(back) if ApiClient.is_slug(back) else Paths.HOME
        return self._after_member_post(outcome, target)

    def saved(self, request: Request, page: PageNumber = 1) -> Response:
        if self._gateway.session(request) is None:
            return RedirectResponse(Paths.LOGIN, status_code=303)
        offset = (page - 1) * self.LIST_SIZE
        outcome = self._gateway.run(
            request,
            lambda token: self._client.saved(token, limit=self.LIST_SIZE, offset=offset),
        )
        if outcome.result is None:
            response: Response = RedirectResponse(Paths.LOGIN, status_code=303)
        else:
            context = {
                "articles": outcome.result.items,
                "pager": Pager.of(outcome.result, page, self.LIST_SIZE),
            }
            response = self._renderer.page(request, "saved.html", context)
            response.headers["cache-control"] = "no-store"
        self._gateway.apply(response, outcome)
        return response

    def _react(self, request: Request, slug: str, reaction: str, token: str, on: bool) -> Response:
        if not self._member_post_allowed(request, token):
            return self._renderer.error(request, 403)
        outcome = self._gateway.run(
            request, lambda access: self._client.react(access, slug, reaction, on)
        )
        return self._after_member_post(outcome, Paths.article(ApiClient.checked_slug(slug)))

    def _member_post_allowed(self, request: Request, token: str) -> bool:
        """A signed-in member's form: the session-bound token must match (CSRF)."""
        cookie = request.cookies.get(MemberCookies.COOKIE_NAME)
        return self._members.logout_allowed(cookie, token)

    def _after_member_post(self, outcome: MemberCall[Any], target: str) -> Response:
        """Back to the page; to the sign-in page when the session could not be renewed."""
        response = RedirectResponse(Paths.LOGIN if outcome.signed_out else target, status_code=303)
        self._gateway.apply(response, outcome)
        return response

    def category(self, request: Request, slug: str, page: PageNumber = 1) -> HTMLResponse:
        category = self._client.category(slug)
        result = self._page_of(page, category=category.slug)
        context = {
            "kind": "category",
            "term": category,
            "articles": result.items,
            "pager": Pager.of(result, page, self.LIST_SIZE),
        }
        return self._renderer.page(request, "taxonomy.html", context)

    def tag(self, request: Request, slug: str, page: PageNumber = 1) -> HTMLResponse:
        tag = self._client.tag(slug)
        result = self._page_of(page, tag=tag.slug)
        context = {
            "kind": "tag",
            "term": tag,
            "articles": result.items,
            "pager": Pager.of(result, page, self.LIST_SIZE),
        }
        return self._renderer.page(request, "taxonomy.html", context)

    def search(self, request: Request, q: Annotated[str, Query(max_length=1000)] = "") -> Response:
        query = " ".join(q.split())[:SEARCH_MAX_LENGTH]
        articles = self._client.articles(limit=self.LIST_SIZE, search=query).items if query else []
        context = {"query": query, "articles": articles}
        return self._renderer.page(request, "search.html", context)

    # --- contact -------------------------------------------------------------------------

    # --- members: sign in (local demo accounts for now) and out -------------------------

    def privacy(self, request: Request) -> HTMLResponse:
        """The KVKK privacy notice (static text in the template)."""
        return self._renderer.page(request, "privacy.html")

    def login_page(self, request: Request) -> HTMLResponse:
        context = {"dev_login": self._settings.dev_login}
        response = self._renderer.page(request, "login.html", context)
        response.headers["cache-control"] = "no-store"
        return response

    def login_accounts(
        self, request: Request, provider: Annotated[str, Query(max_length=10)] = "google"
    ) -> HTMLResponse:
        if not self._settings.dev_login:
            return self._renderer.error(request, 404)
        token = request.cookies.get(CsrfTokens.COOKIE_NAME)
        if not self._csrf.is_valid(token):
            token = self._csrf.issue()
        context = {
            "accounts": self._client.dev_accounts(),
            "provider": "Apple" if provider == "apple" else "Google",
            "csrf_field": CsrfTokens.FIELD_NAME,
            "csrf_token": token,
        }
        response = self._renderer.page(request, "login_accounts.html", context)
        response.set_cookie(
            CsrfTokens.COOKIE_NAME,
            token or "",
            max_age=CsrfTokens.MAX_AGE_SECONDS,
            path=Paths.LOGIN_ACCOUNTS,
            secure=self._settings.secure_cookies,
            httponly=True,
            samesite="strict",
        )
        response.headers["cache-control"] = "no-store"
        return response

    def login_submit(
        self, request: Request, email: FormText = "", csrf_token: FormText = ""
    ) -> Response:
        if not self._settings.dev_login:
            return self._renderer.error(request, 404)
        if not self._csrf.verify(request.cookies.get(CsrfTokens.COOKIE_NAME), csrf_token):
            return self._renderer.error(request, 403)
        pair = self._client.dev_login(email.strip(), self._ip(request))
        me = self._client.me(pair.access_token)
        session = MemberSession(
            name=me.name or me.email,
            role=me.role,
            access_token=pair.access_token,
            refresh_token=pair.refresh_token,
        )
        response = RedirectResponse(Paths.HOME, status_code=303)
        response.set_cookie(
            MemberCookies.COOKIE_NAME,
            self._members.issue(session),
            max_age=MemberCookies.MAX_AGE_SECONDS,
            path="/",
            secure=self._settings.secure_cookies,
            httponly=True,
            samesite="lax",
        )
        return response

    def logout(self, request: Request, logout_token: FormText = "") -> Response:
        cookie = request.cookies.get(MemberCookies.COOKIE_NAME)
        if not self._members.logout_allowed(cookie, logout_token):
            return self._renderer.error(request, 403)
        session = self._members.read(cookie)
        if session is not None:
            try:
                self._client.logout(session.refresh_token, self._ip(request))
            except ApiUnavailableError:
                logger.warning("backend sign-out failed; site cookie cleared anyway")
        response = RedirectResponse(Paths.HOME, status_code=303)
        response.delete_cookie(MemberCookies.COOKIE_NAME, path="/")
        return response

    # --- contact ---------------------------------------------------------------------------

    def contact_form(self, request: Request) -> HTMLResponse:
        return self._contact_page(request, state="form")

    def contact_submit(
        self,
        request: Request,
        name: FormText = "",
        email: FormText = "",
        subject: FormText = "",
        body: FormText = "",
        website: FormText = "",  # honeypot: hidden from people, filled in by bots
        csrf_token: FormText = "",
        captcha: Annotated[str, Form(alias="cf-turnstile-response", max_length=4096)] = "",
    ) -> HTMLResponse:
        if not self._csrf.verify(request.cookies.get(CsrfTokens.COOKIE_NAME), csrf_token):
            return self._renderer.error(request, 403)
        form = ContactForm(name, email, subject, body)
        if website.strip():
            logger.info("contact honeypot filled; message dropped")
            return self._contact_page(request, state="sent")
        if not form.is_valid():
            return self._contact_page(request, state="invalid", form=form, status=400)
        try:
            self._client.send_contact(
                **form.values(), captcha_token=captcha, remote_ip=self._ip(request) or None
            )
        except ContactRejectedError as exc:
            state = {"captcha_failed": "captcha"}.get(exc.code, "invalid")
            if exc.status == 429:
                state = "too_many"
            return self._contact_page(request, state=state, form=form, status=exc.status)
        except ApiUnavailableError:
            return self._contact_page(request, state="unavailable", form=form, status=503)
        self._record_click(request, "contact_sent")
        return self._contact_page(request, state="sent")

    def _contact_page(
        self,
        request: Request,
        *,
        state: str,
        form: ContactForm | None = None,
        status: int = 200,
    ) -> HTMLResponse:
        token = request.cookies.get(CsrfTokens.COOKIE_NAME)
        if not self._csrf.is_valid(token):
            token = self._csrf.issue()
        context = {
            "state": state,
            "form": form.values() if form else {},
            "csrf_field": CsrfTokens.FIELD_NAME,
            "csrf_token": token,
        }
        response = self._renderer.page(request, "contact.html", context, status=status)
        response.set_cookie(
            CsrfTokens.COOKIE_NAME,
            token or "",
            max_age=CsrfTokens.MAX_AGE_SECONDS,
            path=Paths.CONTACT,
            secure=self._settings.secure_cookies,
            httponly=True,
            samesite="strict",
        )
        response.headers["cache-control"] = "no-store"
        return response

    # --- creator sign-up (spec 0008) ---------------------------------------------------------

    def signup_form(self, request: Request) -> HTMLResponse:
        return self._signup_page(request, state="form")

    def signup_submit(
        self,
        request: Request,
        display_name: FormText = "",
        email: FormText = "",
        fields: Annotated[list[str], Form(max_length=6)] = [],  # noqa: B006 (FastAPI default)
        pastor_name: FormText = "",
        special_data_consent: FormText = "",
        full_name: FormText = "",
        birth_date: FormText = "",
        city: FormText = "",
        bio: FormText = "",
        accuracy_confirmed: FormText = "",
        website: FormText = "",  # honeypot: hidden from people, filled in by bots
        csrf_token: FormText = "",
        captcha: Annotated[str, Form(alias="cf-turnstile-response", max_length=4096)] = "",
    ) -> HTMLResponse:
        if not self._csrf.verify(request.cookies.get(CsrfTokens.COOKIE_NAME), csrf_token):
            return self._renderer.error(request, 403)
        text = {
            "display_name": display_name,
            "email": email,
            "pastor_name": pastor_name,
            "full_name": full_name,
            "birth_date": birth_date,
            "city": city,
            "bio": bio,
        }
        boxes = {
            name
            for name, value in (
                ("special_data_consent", special_data_consent),
                ("accuracy_confirmed", accuracy_confirmed),
            )
            if value
        }
        form = SignupForm(text, fields, boxes)
        if website.strip():
            logger.info("sign-up honeypot filled; application dropped")
            return self._signup_page(request, state="sent")
        problem = form.problem()
        if problem is not None:
            return self._signup_page(request, state=problem, form=form, status=400)
        try:
            self._client.send_creator_application(
                form.payload(), captcha_token=captcha, remote_ip=self._ip(request) or None
            )
        except ApplicationRejectedError as exc:
            state = {"captcha_failed": "captcha"}.get(exc.code, exc.code)
            if exc.status == 429:
                state = "too_many"
            return self._signup_page(request, state=state, form=form, status=exc.status)
        except ApiUnavailableError:
            return self._signup_page(request, state="unavailable", form=form, status=503)
        self._record_click(request, "signup_sent")
        return self._signup_page(request, state="sent")

    def _signup_page(
        self,
        request: Request,
        *,
        state: str,
        form: SignupForm | None = None,
        status: int = 200,
    ) -> HTMLResponse:
        token = request.cookies.get(CsrfTokens.COOKIE_NAME)
        if not self._csrf.is_valid(token):
            token = self._csrf.issue()
        context = {
            "state": state,
            "form": form.values() if form else {"fields": []},
            "field_values": SignupForm.FIELDS,
            "csrf_field": CsrfTokens.FIELD_NAME,
            "csrf_token": token,
        }
        response = self._renderer.page(request, "creator_signup.html", context, status=status)
        response.set_cookie(
            CsrfTokens.COOKIE_NAME,
            token or "",
            max_age=CsrfTokens.MAX_AGE_SECONDS,
            path=Paths.CREATOR_SIGNUP,
            secure=self._settings.secure_cookies,
            httponly=True,
            samesite="strict",
        )
        response.headers["cache-control"] = "no-store"
        return response

    # --- beacon, health, SEO -------------------------------------------------------------

    async def beacon(self, request: Request) -> Response:
        """Clicks from site.js (navigator.sendBeacon), counted only when they pass the click
        filter (spec 0002 CB-6). Always 204: nothing to tell the sender."""
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > self.BEACON_MAX_BYTES:
                return Response(status_code=204)
        name = self._click_name(bytes(raw))
        if name:
            self._record_click(request, name)
        return Response(status_code=204)

    def health(self) -> PlainTextResponse:
        return PlainTextResponse("ok")

    def robots(self) -> PlainTextResponse:
        return PlainTextResponse(self._robots.render())

    def sitemap(self) -> Response:
        return Response(self._sitemap.render(), media_type="application/xml")

    # --- helpers -------------------------------------------------------------------------

    def _page_of(
        self,
        page: int,
        *,
        category: str | None = None,
        tag: str | None = None,
        kind: str | None = None,
    ) -> ArticlePage:
        offset = (page - 1) * self.LIST_SIZE
        result = self._client.articles(
            limit=self.LIST_SIZE, offset=offset, category=category, tag=tag, kind=kind
        )
        if page > 1 and not result.items:
            raise NotFoundError("page out of range")
        return result

    def _record_click(self, request: Request, name: str) -> None:
        """Only a click that passes every filter (app.clicks) reaches the counts."""
        if self._clicks.counts(request, name):
            self._insights.record_click(
                name, request.headers.get("user-agent", ""), self._ip(request)
            )

    def _count_view(self, slug: str, visitor_hash: str) -> None:
        try:
            self._client.count_view(slug, visitor_hash)
        except (ApiUnavailableError, NotFoundError) as exc:
            logger.warning("view not counted: %s", type(exc).__name__)

    @staticmethod
    def _click_name(raw: bytes) -> str | None:
        try:
            data: Any = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(data, dict) or data.get("kind") != "click":
            return None
        name = data.get("name")
        return name if isinstance(name, str) else None

    @staticmethod
    def _ip(request: Request) -> str:
        return request.client.host if request.client else ""
