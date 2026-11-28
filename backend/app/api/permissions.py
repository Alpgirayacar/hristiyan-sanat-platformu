"""Who may call which endpoint. One table, checked on every request (docs/security.md).

Each endpoint names the LOWEST caller kind allowed; every higher kind is allowed too:
  anonymous < site < editor < admin < superadmin
An endpoint missing from the table is SUPERADMIN only (closed by default), and a test fails until
it is added here.
"""

from app.service.auth import ADMIN, ANONYMOUS, CREATOR, EDITOR, MEMBER, SITE, SUPERADMIN

PUBLIC = ANONYMOUS
V1 = "/api/v1"

RULES: dict[tuple[str, str], str] = {
    ("GET", "/health"): PUBLIC,
    # Signing in: anyone may try (rate limited); the credential decides.
    ("POST", "/auth/google"): PUBLIC,
    ("POST", "/auth/dev-login"): PUBLIC,
    # Local only: the service answers 403 unless AUTH_DEV_LOGIN is on.
    ("GET", "/auth/dev-accounts"): PUBLIC,
    ("POST", "/auth/refresh"): PUBLIC,
    ("POST", "/auth/logout"): PUBLIC,
    # Every signed-in person: members (site, app), creators and staff (panel).
    ("GET", "/auth/me"): MEMBER,
    # What the public site reads (published content only, enforced by the service) and writes.
    ("GET", "/articles"): SITE,
    ("GET", "/articles/{slug}"): SITE,
    ("POST", "/articles/{slug}/views"): SITE,
    ("GET", "/categories"): SITE,
    ("GET", "/categories/{slug}"): SITE,
    ("GET", "/tags"): SITE,
    ("GET", "/tags/{slug}"): SITE,
    ("GET", "/authors"): SITE,
    ("GET", "/authors/{slug}"): SITE,
    ("GET", "/site-settings"): SITE,
    # The home page's picks: published works and public creator fields only.
    ("GET", "/discover"): SITE,
    ("GET", "/redirects/resolve"): SITE,
    ("POST", "/contact-messages"): SITE,
    # The creator sign-up form (spec 0008): no account yet, captcha-checked.
    ("POST", "/creator-applications"): SITE,
    ("POST", "/analytics/events"): SITE,
    # Content (editors and up).
    ("POST", "/articles"): EDITOR,
    ("PATCH", "/articles/{slug}"): EDITOR,
    ("DELETE", "/articles/{slug}"): EDITOR,
    ("POST", "/articles/import-document"): EDITOR,
    ("POST", "/categories"): EDITOR,
    ("PATCH", "/categories/{slug}"): EDITOR,
    ("DELETE", "/categories/{slug}"): EDITOR,
    ("POST", "/tags"): EDITOR,
    ("PATCH", "/tags/{slug}"): EDITOR,
    ("DELETE", "/tags/{slug}"): EDITOR,
    ("POST", "/authors"): EDITOR,
    ("PATCH", "/authors/{slug}"): EDITOR,
    ("DELETE", "/authors/{slug}"): EDITOR,
    # Creators upload their own covers and audio (the type is checked from the content).
    ("POST", "/files"): CREATOR,
    ("GET", "/files/{file_id}"): EDITOR,
    ("DELETE", "/files/{file_id}"): EDITOR,
    ("GET", "/analytics/summary"): EDITOR,
    # Visitor numbers from Cloudflare Web Analytics, read only (spec 0002).
    ("GET", "/analytics/cloudflare"): EDITOR,
    ("GET", "/analytics/cloudflare/history"): EDITOR,
    # A creator's own profile and works: ownership and fields are checked by WorkService.
    ("GET", "/me/creator"): CREATOR,
    ("PUT", "/me/creator"): CREATOR,
    ("GET", "/me/works"): CREATOR,
    ("POST", "/me/works"): CREATOR,
    ("GET", "/me/works/{slug}"): CREATOR,
    ("PATCH", "/me/works/{slug}"): CREATOR,
    ("DELETE", "/me/works/{slug}"): CREATOR,
    ("POST", "/me/works/{slug}/submit"): CREATOR,
    # Members: likes, saves, follows (spec 0005). Only published works; checked by SocialService.
    ("PUT", "/works/{slug}/like"): MEMBER,
    ("DELETE", "/works/{slug}/like"): MEMBER,
    ("PUT", "/works/{slug}/save"): MEMBER,
    ("DELETE", "/works/{slug}/save"): MEMBER,
    ("GET", "/me/work-state/{slug}"): MEMBER,
    ("GET", "/me/saved"): MEMBER,
    ("PUT", "/creators/{slug}/follow"): MEMBER,
    ("DELETE", "/creators/{slug}/follow"): MEMBER,
    ("GET", "/me/following"): MEMBER,
    # Moderation (editors and up).
    ("GET", "/moderation/works"): EDITOR,
    ("POST", "/moderation/works/{slug}/approve"): EDITOR,
    ("POST", "/moderation/works/{slug}/reject"): EDITOR,
    # Trusting a creator lets their works skip review: admins only.
    ("PATCH", "/moderation/creators/{slug}"): ADMIN,
    # Messages, settings, redirects (admins and up).
    ("GET", "/contact-messages"): ADMIN,
    ("GET", "/contact-messages/{message_id}"): ADMIN,
    ("PATCH", "/contact-messages/{message_id}"): ADMIN,
    ("DELETE", "/contact-messages/{message_id}"): ADMIN,
    # Creator applications: approving opens an account, so admins and up (spec 0008).
    ("GET", "/creator-applications"): ADMIN,
    ("GET", "/creator-applications/{application_id}"): ADMIN,
    ("POST", "/creator-applications/{application_id}/approve"): ADMIN,
    ("POST", "/creator-applications/{application_id}/reject"): ADMIN,
    ("PUT", "/site-settings/{key}"): ADMIN,
    ("DELETE", "/site-settings/{key}"): ADMIN,
    ("GET", "/redirects"): ADMIN,
    ("POST", "/redirects"): ADMIN,
    ("DELETE", "/redirects/{redirect_id}"): ADMIN,
    # Users and the audit log (super admins only).
    ("GET", "/users"): SUPERADMIN,
    ("POST", "/users"): SUPERADMIN,
    ("PATCH", "/users/{user_id}"): SUPERADMIN,
    ("DELETE", "/users/{user_id}"): SUPERADMIN,
    ("GET", "/audit-log"): SUPERADMIN,
}

RATE_LIMITED = frozenset({"/auth/google", "/auth/dev-login", "/auth/refresh"})


def relative(route_path: str) -> str:
    return route_path[len(V1) :] if route_path.startswith(V1) else route_path


def minimum_kind(method: str, route_path: str) -> str:
    """The lowest caller kind that may use this endpoint (route path as declared)."""
    return RULES.get((method.upper(), relative(route_path)), SUPERADMIN)
