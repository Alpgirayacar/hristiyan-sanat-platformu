"""docs/open-issues.md items 2-5: sign-in limit per visitor through the site, one notification per
person and work, a write limit for members, blocked users' works hidden from the site."""

import pytest
from sqlalchemy import Engine, text

from app.core.rate_limit import SlidingWindowRateLimiter
from tests.integration.conftest import Api

pytestmark = pytest.mark.integration

V1 = "/api/v1"


def _real_sign_in_limit(api: Api) -> None:
    """The test settings raise the sign-in limit; these tests need the default (10 a minute)."""
    api.client.app.state.auth_rate_limiter = SlidingWindowRateLimiter(10)  # type: ignore[attr-defined]


def _published_work(api: Api) -> tuple[str, dict[str, str], str]:
    """(work slug, creator headers, creator email) of a published poem."""
    email = "sair@example.com"
    poet = api.headers_for("creator", email)
    api.client.put(
        f"{V1}/me/creator", json={"fields": ["poet"], "accuracy_confirmed": True}, headers=poet
    )
    slug = api.client.post(
        f"{V1}/me/works",
        json={"kind": "poem", "title": "Isik", "body_html": "<p>dize</p>"},
        headers=poet,
    ).json()["slug"]
    api.client.post(f"{V1}/me/works/{slug}/submit", json={"rights_declared": True}, headers=poet)
    approved = api.client.post(
        f"{V1}/moderation/works/{slug}/approve", headers=api.headers_for("editor")
    )
    assert approved.status_code == 200, approved.text
    return slug, poet, email


def test_item2_the_site_names_each_visitor_for_the_sign_in_limit(api: Api) -> None:
    _real_sign_in_limit(api)
    refresh = f"{V1}/auth/refresh"
    body = {"refresh_token": "x" * 40}
    for n in range(11):  # 11 members, one each, through the site: none is limited
        headers = api.site | {"X-Client-Address": f"10.0.0.{n}"}
        assert api.client.post(refresh, json=body, headers=headers).status_code == 401
    one = api.site | {"X-Client-Address": "10.0.1.1"}
    answers = [api.client.post(refresh, json=body, headers=one).status_code for _ in range(11)]
    assert answers[:10] == [401] * 10
    assert answers[10] == 429


def test_item2_a_visitor_address_without_the_site_key_is_ignored(api: Api) -> None:
    _real_sign_in_limit(api)
    refresh = f"{V1}/auth/refresh"
    body = {"refresh_token": "x" * 40}
    answers = [
        api.client.post(refresh, json=body, headers={"X-Client-Address": f"10.9.9.{n}"}).status_code
        for n in range(11)
    ]
    assert answers[10] == 429


def test_item3_like_unlike_like_notifies_once(api: Api, engine: Engine) -> None:
    slug, _, _ = _published_work(api)
    member = api.headers_for("member", "uye@example.com")
    for method in ("put", "delete", "put", "delete", "put"):
        response = getattr(api.client, method)(f"{V1}/works/{slug}/like", headers=member)
        assert response.status_code == 200, response.text
    with engine.connect() as connection:
        likes = connection.execute(
            text("SELECT count(*) FROM notifications WHERE type = 'like'")
        ).scalar_one()
    assert likes == 1


def test_item4_a_member_cannot_write_without_limit(api: Api) -> None:
    slug, _, _ = _published_work(api)
    member = api.headers_for("member", "uye@example.com")
    answers = [
        api.client.put(f"{V1}/works/{slug}/save", headers=member).status_code for _ in range(61)
    ]
    assert answers[:60] == [200] * 60
    assert answers[60] == 429


def test_item5_a_blocked_creator_disappears_from_the_site(api: Api) -> None:
    slug, poet, email = _published_work(api)
    profile = api.client.get(f"{V1}/me/creator", headers=poet).json()["slug"]
    assert api.client.get(f"{V1}/articles/{slug}", headers=api.site).status_code == 200
    superadmin = api.headers_for()
    users = api.client.get(f"{V1}/users", headers=superadmin).json()
    user_id = next(u["id"] for u in users if u["email"] == email)
    blocked = api.client.patch(
        f"{V1}/users/{user_id}", json={"is_active": False}, headers=superadmin
    )
    assert blocked.status_code == 200, blocked.text

    assert api.client.get(f"{V1}/articles/{slug}", headers=api.site).status_code == 404
    listed = api.client.get(f"{V1}/articles", headers=api.site).json()
    assert slug not in [item["slug"] for item in listed["items"]]
    assert api.client.get(f"{V1}/authors/{profile}", headers=api.site).status_code == 404
    authors = api.client.get(f"{V1}/authors", headers=api.site).json()
    assert profile not in [a["slug"] for a in authors]
    member = api.headers_for("member", "uye@example.com")
    assert api.client.put(f"{V1}/works/{slug}/like", headers=member).status_code == 404
    # Staff still see everything in the panel.
    editor = api.headers_for("editor", "ed@example.com")
    assert api.client.get(f"{V1}/articles/{slug}", headers=editor).status_code == 200
