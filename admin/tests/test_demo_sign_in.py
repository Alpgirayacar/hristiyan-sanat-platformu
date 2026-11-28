"""Spec 0003: the panel's Google / Apple buttons sign in as a demo account (local only), and only
panel roles (creator and up, spec 0004) may stay signed in."""

import httpx
import respx
from flask.testing import FlaskClient

from tests.conftest import API, csrf_token, token_pair

ACCOUNTS = [
    {"email": "admin1@demo.example.com", "name": "Admin 1", "role": "superadmin"},
    {"email": "sair@demo.example.com", "name": "Deneme Sair", "role": "creator"},
    {"email": "uye1@demo.example.com", "name": "Deneme Uye 1", "role": "member"},
]


def test_buttons_open_a_list_of_staff_demo_accounts(
    client: FlaskClient, api: respx.MockRouter
) -> None:
    login = client.get("/login").get_data(as_text=True)
    assert "/login/dev?provider=google" in login
    assert "/login/dev?provider=apple" in login
    api.get(f"{API}/auth/dev-accounts").mock(return_value=httpx.Response(200, json=ACCOUNTS))
    page = client.get("/login/dev?provider=apple").get_data(as_text=True)
    assert "admin1@demo.example.com" in page
    # Spec 0004: creators use the panel (their works); members never do.
    assert "sair@demo.example.com" in page
    assert "uye1@demo.example.com" not in page


def test_picking_an_account_signs_in_as_it(client: FlaskClient, api: respx.MockRouter) -> None:
    dev = api.post(f"{API}/auth/dev-login").mock(
        return_value=httpx.Response(200, json=token_pair())
    )
    api.get(f"{API}/auth/me").mock(
        return_value=httpx.Response(
            200, json={"id": 1, "email": "admin1@demo.example.com", "role": "superadmin"}
        )
    )
    token = csrf_token(client)
    response = client.post(
        "/login/dev", data={"csrf_token": token, "email": "admin1@demo.example.com"}
    )
    assert response.status_code == 302
    assert b'"email":"admin1@demo.example.com"' in dev.calls.last.request.content
    with client.session_transaction() as session:
        assert session["role"] == "superadmin"


def test_a_member_is_signed_out_again_at_once(client: FlaskClient, api: respx.MockRouter) -> None:
    api.post(f"{API}/auth/dev-login").mock(return_value=httpx.Response(200, json=token_pair()))
    api.get(f"{API}/auth/me").mock(
        return_value=httpx.Response(
            200, json={"id": 3, "email": "uye1@demo.example.com", "role": "member"}
        )
    )
    logout = api.post(f"{API}/auth/logout").mock(return_value=httpx.Response(204))
    token = csrf_token(client)
    response = client.post(
        "/login/dev", data={"csrf_token": token, "email": "uye1@demo.example.com"}
    )
    assert response.status_code == 403
    assert logout.called
    with client.session_transaction() as session:
        assert "access_token" not in session
        assert "role" not in session


def test_the_account_list_is_closed_without_dev_login(make_app) -> None:  # type: ignore[no-untyped-def]
    client = make_app(dev_login=False).test_client()
    assert client.get("/login/dev").status_code == 403
