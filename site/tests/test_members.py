"""Spec 0003: members sign in on the site (local demo accounts) and out."""

import re
from collections.abc import Callable

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.member_session import MemberCookies, MemberSession
from tests.conftest import API_URL, BROWSER_UA, make_settings

LOCAL_URL = "http://localhost:8080"
DEV_ACCOUNTS_URL = f"{API_URL}/api/v1/auth/dev-accounts"
DEV_LOGIN_URL = f"{API_URL}/api/v1/auth/dev-login"
ME_URL = f"{API_URL}/api/v1/auth/me"
LOGOUT_URL = f"{API_URL}/api/v1/auth/logout"
MEMBER = {"email": "uye1@demo.example.com", "name": "Deneme Uye 1", "role": "member"}


@pytest.fixture
def local_client(make_app: Callable[..., FastAPI]) -> TestClient:
    app = make_app(dev_login=True, public_base_url=LOCAL_URL)
    return TestClient(
        app, base_url=LOCAL_URL, headers={"user-agent": BROWSER_UA}, follow_redirects=False
    )


def _sign_in(client: TestClient, api: respx.MockRouter) -> respx.Route:
    api.get(DEV_ACCOUNTS_URL).mock(return_value=httpx.Response(200, json=[MEMBER]))
    login = api.post(DEV_LOGIN_URL).mock(
        return_value=httpx.Response(
            200, json={"access_token": "a" * 40, "refresh_token": "r" * 40, "expires_in": 900}
        )
    )
    api.get(ME_URL).mock(return_value=httpx.Response(200, json={"id": 7, **MEMBER}))
    page = client.get("/login/accounts?provider=apple")
    assert page.status_code == 200
    assert "Apple" in page.text
    assert MEMBER["name"] in page.text
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
    assert token
    response = client.post(
        "/login/accounts", data={"csrf_token": token.group(1), "email": MEMBER["email"]}
    )
    assert response.status_code == 303
    return login


def test_member_signs_in_with_a_demo_account_and_sees_their_name(
    local_client: TestClient, api: respx.MockRouter
) -> None:
    login = _sign_in(local_client, api)
    assert b'"client":"site"' in login.calls.last.request.content
    cookie = local_client.cookies.get(MemberCookies.COOKIE_NAME)
    assert cookie
    page = local_client.get("/login")
    assert MEMBER["name"] in page.text
    assert 'name="logout_token"' in page.text


def test_logout_needs_the_session_bound_token(
    local_client: TestClient, api: respx.MockRouter
) -> None:
    _sign_in(local_client, api)
    logout = api.post(LOGOUT_URL).mock(return_value=httpx.Response(204))
    assert local_client.post("/logout", data={"logout_token": "forged"}).status_code == 403
    assert not logout.called
    page = local_client.get("/login")
    token = re.search(r'name="logout_token" value="([^"]+)"', page.text)
    assert token
    response = local_client.post("/logout", data={"logout_token": token.group(1)})
    assert response.status_code == 303
    assert logout.called
    assert MemberCookies.COOKIE_NAME not in response.cookies or not response.cookies.get(
        MemberCookies.COOKIE_NAME
    )


def test_sign_in_without_csrf_token_is_refused(
    local_client: TestClient, api: respx.MockRouter
) -> None:
    login = api.post(DEV_LOGIN_URL).mock(return_value=httpx.Response(200, json={}))
    response = local_client.post("/login/accounts", data={"email": MEMBER["email"]})
    assert response.status_code == 403
    assert not login.called


def test_demo_accounts_are_hidden_when_dev_login_is_off(client: TestClient) -> None:
    assert client.get("/login/accounts").status_code == 404
    assert client.post("/login/accounts", data={"email": MEMBER["email"]}).status_code == 404
    assert "disabled" in client.get("/login").text


def test_dev_login_is_refused_on_an_https_address() -> None:
    with pytest.raises(ValueError, match="SITE_DEV_LOGIN"):
        make_settings(dev_login=True)


def test_a_tampered_member_cookie_is_ignored() -> None:
    cookies = MemberCookies(b"test-salt-0123456789abcdef")
    value = cookies.issue(MemberSession("Ali", "member", "a" * 40, "r" * 40))
    assert cookies.read(value) == MemberSession("Ali", "member", "a" * 40, "r" * 40)
    body, signature = value.split(".")
    forged = MemberCookies(b"another-secret-0123456789").issue(
        MemberSession("Ali", "superadmin", "a" * 40, "r" * 40)
    )
    assert cookies.read(forged) is None
    assert cookies.read(f"{body}x.{signature}") is None
    assert cookies.read("garbage") is None
