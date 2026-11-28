"""Response headers, the sign-in guard and safe post-login redirects."""

from urllib.parse import urlsplit

from flask import Response, abort, redirect, request, url_for
from werkzeug.wrappers import Response as WerkzeugResponse

from app.session_store import ROLE_EDITOR, TokenStore

# Endpoints anyone may open without a session.
PUBLIC_ENDPOINTS = frozenset(
    {
        "auth.login",
        "auth.google_start",
        "auth.google_callback",
        "auth.dev_login",
        "auth.dev_accounts",
        "health.healthz",
        "static",
    }
)
# What a creator (the only panel role below editor) may open: their own works and profile, the
# start page (it sends them to their works) and signing out. Every other page, also any page
# added later, is for editors and up (closed by default, like the backend's permission table).
CREATOR_BLUEPRINTS = frozenset({"works"})
CREATOR_ENDPOINTS = frozenset({"dashboard.index", "auth.logout"})


class SecurityHeaders:
    """Strict headers on every response. No inline script or style is allowed anywhere: the
    templates load /static files only. HSTS is set by the TLS-terminating reverse proxy."""

    def __init__(self, media_origin: str | None) -> None:
        media = f" {media_origin}" if media_origin else ""
        csp = (
            "default-src 'self'; "
            f"img-src 'self'{media}; "
            f"media-src 'self'{media}; "
            "script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'"
        )
        self.headers = {
            "Content-Security-Policy": csp,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "same-origin",
            "Cache-Control": "no-store",
        }

    def apply(self, response: Response) -> Response:
        for name, value in self.headers.items():
            response.headers[name] = value
        return response


def safe_next_path(value: str | None) -> str:
    """A panel-internal path to return to after sign-in, or "/" (never another site)."""
    if not value or not value.startswith("/") or value.startswith(("//", "/\\")):
        return "/"
    if any(ch in value for ch in ("\\", "\r", "\n", "\t")) or any(ord(ch) < 32 for ch in value):
        return "/"
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        return "/"
    return value


class LoginGuard:
    """Every non-public endpoint needs a signed-in session (runs before CSRF, so a visitor
    without a session is sent to the sign-in page, not shown a CSRF error)."""

    def __init__(self, tokens: TokenStore) -> None:
        self._tokens = tokens

    def __call__(self) -> WerkzeugResponse | None:
        if request.endpoint in PUBLIC_ENDPOINTS or self._tokens.is_signed_in:
            return None
        next_path = request.full_path.rstrip("?") if request.method == "GET" else ""
        return redirect(url_for("auth.login", next=safe_next_path(next_path)))


class StaffGuard:
    """Below editor, only the creator pages open; every other page answers 403 before any
    backend call. A convenience only: the backend checks every call itself. Runs after
    LoginGuard, so here the user is signed in (or the page is public)."""

    def __init__(self, tokens: TokenStore) -> None:
        self._tokens = tokens

    def __call__(self) -> None:
        user = self._tokens.user
        endpoint = request.endpoint
        if user is None or endpoint is None or endpoint in PUBLIC_ENDPOINTS:
            return  # public pages; an unknown path becomes the 404 page
        if user.at_least(ROLE_EDITOR):
            return
        if request.blueprint in CREATOR_BLUEPRINTS or endpoint in CREATOR_ENDPOINTS:
            return
        abort(403)
