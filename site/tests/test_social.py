"""Spec 0005: likes, saves and follows on the site, with the silent token refresh."""

import re

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.member_session import MemberCookies, MemberSession
from tests.conftest import API_URL, ARTICLES_URL, BROWSER_UA

LOCAL_URL = "http://localhost:8080"
SALT = b"test-salt-0123456789abcdef"
STATE_URL = f"{API_URL}/api/v1/me/work-state/isik"
LIKE_URL = f"{API_URL}/api/v1/works/isik/like"
FOLLOW_URL = f"{API_URL}/api/v1/creators/deneme-sair/follow"
REFRESH_URL = f"{API_URL}/api/v1/auth/refresh"
SAVED_URL = f"{API_URL}/api/v1/me/saved"
WORK = {
    "title": "Isik",
    "slug": "isik",
    "status": "published",
    "kind": "poem",
    "like_count": 3,
    "authors": [{"name": "Deneme Sair", "slug": "deneme-sair"}],
    "body_html": "<p>dize</p>",
}
STATE = {"liked": False, "saved": False, "like_count": 3, "following": []}


@pytest.fixture
def member_client(make_app) -> TestClient:  # type: ignore[no-untyped-def]
    app: FastAPI = make_app(public_base_url=LOCAL_URL)
    client = TestClient(
        app, base_url=LOCAL_URL, headers={"user-agent": BROWSER_UA}, follow_redirects=False
    )
    cookie = MemberCookies(SALT).issue(MemberSession("Uye", "member", "a" * 40, "r" * 40))
    client.cookies.set(MemberCookies.COOKIE_NAME, cookie)
    return client


def _work_page(client: TestClient, api: respx.MockRouter) -> httpx.Response:
    api.get(f"{ARTICLES_URL}/isik").mock(return_value=httpx.Response(200, json=WORK))
    api.post(f"{ARTICLES_URL}/isik/views").mock(
        return_value=httpx.Response(200, json={"counted": True, "view_count": 1})
    )
    page = client.get("/articles/isik")
    assert page.status_code == 200
    return page


def _page_token(client: TestClient, api: respx.MockRouter) -> str:
    match = re.search(r'name="member_token" value="([^"]+)"', _work_page(client, api).text)
    assert match
    return match.group(1)


def _set_cookie(response: httpx.Response) -> str:
    """The member cookie the response sets ("" when it drops it)."""
    for header in response.headers.get_list("set-cookie"):
        if header.startswith(MemberCookies.COOKIE_NAME + "="):
            return header.split(";")[0].split("=", 1)[1].strip('"')
    raise AssertionError("no member cookie set")


def test_a_visitor_sees_the_count_and_a_sign_in_link(
    client: TestClient, api: respx.MockRouter
) -> None:
    api.get(f"{ARTICLES_URL}/isik").mock(return_value=httpx.Response(200, json=WORK))
    api.post(f"{ARTICLES_URL}/isik/views").mock(
        return_value=httpx.Response(200, json={"counted": True, "view_count": 1})
    )
    page = client.get("/articles/isik").text
    assert "3 " in page
    assert 'href="/login"' in page
    assert 'name="member_token"' not in page


def test_a_member_likes_a_work(member_client: TestClient, api: respx.MockRouter) -> None:
    api.get(STATE_URL).mock(return_value=httpx.Response(200, json=STATE))
    token = _page_token(member_client, api)
    like = api.put(LIKE_URL).mock(
        return_value=httpx.Response(200, json=STATE | {"liked": True, "like_count": 4})
    )
    response = member_client.post("/articles/isik/like", data={"member_token": token, "on": "1"})
    assert response.status_code == 303
    assert response.headers["location"] == "/articles/isik"
    assert like.calls.last.request.headers["authorization"] == "Bearer " + "a" * 40


def test_a_member_post_without_the_session_token_is_refused(
    member_client: TestClient, api: respx.MockRouter
) -> None:
    like = api.put(LIKE_URL).mock(return_value=httpx.Response(200, json=STATE))
    response = member_client.post("/articles/isik/like", data={"member_token": "forged"})
    assert response.status_code == 403
    assert not like.called
    follow = api.put(FOLLOW_URL).mock(return_value=httpx.Response(200, json={}))
    assert member_client.post("/creators/deneme-sair/follow", data={}).status_code == 403
    assert not follow.called


def test_an_expired_access_token_is_renewed_silently(
    member_client: TestClient, api: respx.MockRouter
) -> None:
    api.get(STATE_URL).mock(
        side_effect=[
            httpx.Response(401, json={"code": "token_expired"}),
            httpx.Response(200, json=STATE),
        ]
    )
    refresh = api.post(REFRESH_URL).mock(
        return_value=httpx.Response(
            200, json={"access_token": "b" * 40, "refresh_token": "s" * 40, "expires_in": 900}
        )
    )
    page = _work_page(member_client, api)
    assert refresh.called
    assert 'name="member_token"' in page.text
    renewed = MemberCookies(SALT).read(_set_cookie(page))
    assert renewed is not None
    assert renewed.access_token == "b" * 40
    assert renewed.refresh_token == "s" * 40
    # The site names the visitor for the backend's per-visitor sign-in limit.
    assert refresh.calls.last.request.headers["x-client-address"]


def test_a_refused_refresh_signs_the_member_out(
    member_client: TestClient, api: respx.MockRouter
) -> None:
    api.get(SAVED_URL).mock(return_value=httpx.Response(401, json={"code": "session_ended"}))
    api.post(REFRESH_URL).mock(return_value=httpx.Response(401, json={"code": "refresh_invalid"}))
    response = member_client.get("/saved")
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert _set_cookie(response) == ""


def test_saved_works_page(member_client: TestClient, api: respx.MockRouter) -> None:
    api.get(SAVED_URL).mock(
        return_value=httpx.Response(
            200, json={"items": [WORK], "total": 1, "limit": 20, "offset": 0}
        )
    )
    page = member_client.get("/saved")
    assert page.status_code == 200
    assert 'href="/articles/isik"' in page.text


def test_saved_page_needs_a_member(client: TestClient) -> None:
    response = client.get("/saved")
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_a_page_rendered_before_a_refresh_still_posts_a_valid_token(
    member_client: TestClient, api: respx.MockRouter
) -> None:
    """The form token survives the silent refresh that happens while the page is rendered."""
    api.get(STATE_URL).mock(
        side_effect=[
            httpx.Response(401, json={"code": "token_expired"}),
            httpx.Response(200, json=STATE),
        ]
    )
    api.post(REFRESH_URL).mock(
        return_value=httpx.Response(
            200, json={"access_token": "b" * 40, "refresh_token": "s" * 40, "expires_in": 900}
        )
    )
    page = _work_page(member_client, api)
    token = re.search(r'name="member_token" value="([^"]+)"', page.text)
    assert token
    member_client.cookies.clear()
    member_client.cookies.set(MemberCookies.COOKIE_NAME, _set_cookie(page))
    like = api.put(LIKE_URL).mock(return_value=httpx.Response(200, json=STATE | {"liked": True}))
    response = member_client.post(
        "/articles/isik/like", data={"member_token": token.group(1), "on": "1"}
    )
    assert response.status_code == 303
    assert like.calls.last.request.headers["authorization"] == "Bearer " + "b" * 40
