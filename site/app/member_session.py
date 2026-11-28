"""The signed-in member's session on the site: one signed, HttpOnly cookie.

The cookie holds the backend tokens (access + refresh), the member's name and role, as
"<base64url(json)>.<HMAC-SHA256>". The signature (key domain-separated from the CSRF and visitor
keys) stops a browser from editing it; HttpOnly keeps page scripts away from the tokens. The site
never trusts the role for a decision: the backend checks every token on every call.

Logging out is a POST protected by a session-bound token: HMAC(key, cookie value). Another site
cannot read the cookie, so it cannot build the token.
"""

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import asdict, dataclass

MAX_COOKIE_LENGTH = 3800


@dataclass(frozen=True, slots=True)
class MemberSession:
    name: str
    role: str
    access_token: str
    refresh_token: str


class MemberCookies:
    COOKIE_NAME = "member_session"
    MAX_AGE_SECONDS = 30 * 24 * 60 * 60
    _DOMAIN = b"site-member-v1"
    _LOGOUT_DOMAIN = b"site-member-logout-v1"

    def __init__(self, secret: bytes) -> None:
        if not secret:
            raise ValueError("secret must not be empty")
        self._key = hmac.new(secret, self._DOMAIN, hashlib.sha256).digest()
        self._logout_key = hmac.new(secret, self._LOGOUT_DOMAIN, hashlib.sha256).digest()

    def issue(self, session: MemberSession) -> str:
        payload = json.dumps(asdict(session), separators=(",", ":")).encode()
        body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
        value = f"{body}.{self._sign(body)}"
        if len(value) > MAX_COOKIE_LENGTH:
            raise ValueError("member session too large for a cookie")
        return value

    def read(self, value: str | None) -> MemberSession | None:
        if not value or len(value) > MAX_COOKIE_LENGTH or value.count(".") != 1:
            return None
        body, signature = value.split(".")
        if not hmac.compare_digest(signature, self._sign(body)):
            return None
        try:
            data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
            return MemberSession(
                name=str(data["name"]),
                role=str(data["role"]),
                access_token=str(data["access_token"]),
                refresh_token=str(data["refresh_token"]),
            )
        except binascii.Error, ValueError, KeyError, TypeError:
            return None

    def logout_token(self, value: str) -> str:
        return hmac.new(self._logout_key, value.encode(), hashlib.sha256).hexdigest()

    def logout_allowed(self, value: str | None, token: str | None) -> bool:
        if not value or not token:
            return False
        return hmac.compare_digest(token.encode(), self.logout_token(value).encode())

    def _sign(self, body: str) -> str:
        return hmac.new(self._key, body.encode(), hashlib.sha256).hexdigest()
