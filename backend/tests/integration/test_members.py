"""Spec 0003: demo sign-in, the demo account list, members and creators (local dev login on)."""

import pytest

from tests.integration.conftest import Api

pytestmark = pytest.mark.integration


def _create(api: Api, email: str, role: str) -> None:
    response = api.client.post(
        "/api/v1/users", json={"email": email, "role": role}, headers=api.headers_for()
    )
    assert response.status_code == 201, response.text


def test_dev_login_signs_in_as_a_demo_account(api: Api) -> None:
    _create(api, "uye1@demo.example.com", "member")
    response = api.client.post(
        "/api/v1/auth/dev-login", json={"client": "site", "email": "uye1@demo.example.com"}
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    me = api.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "uye1@demo.example.com"
    assert me.json()["role"] == "member"


def test_dev_login_refuses_any_address_that_is_not_a_demo_account(api: Api) -> None:
    _create(api, "real.person@example.com", "admin")
    for email in ("real.person@example.com", "nobody@demo.example.com"):
        response = api.client.post("/api/v1/auth/dev-login", json={"email": email})
        assert response.status_code == 403, email
        assert response.json()["code"] == "user_not_allowed"


def test_dev_accounts_lists_only_active_demo_accounts_highest_role_first(api: Api) -> None:
    _create(api, "uye1@demo.example.com", "member")
    _create(api, "admin1@demo.example.com", "superadmin")
    _create(api, "sair@demo.example.com", "creator")
    _create(api, "someone@example.com", "editor")
    response = api.client.get("/api/v1/auth/dev-accounts")
    assert response.status_code == 200
    emails = [account["email"] for account in response.json()]
    assert emails == ["admin1@demo.example.com", "sair@demo.example.com", "uye1@demo.example.com"]


def test_a_member_sees_published_works_only_and_no_staff_endpoint(api: Api) -> None:
    editor = api.headers_for("editor")
    for title, status in (("Taslak", "draft"), ("Yayinda", "published")):
        created = api.client.post(
            "/api/v1/articles", json={"title": title, "status": status}, headers=editor
        )
        assert created.status_code == 201, created.text
    member = api.headers_for("member", "uye@example.com")
    listed = api.client.get("/api/v1/articles", headers=member)
    assert listed.status_code == 200
    assert [item["title"] for item in listed.json()["items"]] == ["Yayinda"]
    assert api.client.get("/api/v1/articles/taslak", headers=member).status_code == 404
    assert api.client.post("/api/v1/tags", json={"name": "x"}, headers=member).status_code == 403
    creator = api.headers_for("creator", "sair@example.com")
    assert api.client.get("/api/v1/analytics/summary", headers=creator).status_code == 403


def test_a_member_never_gets_a_panel_session(api: Api) -> None:
    _create(api, "uye1@demo.example.com", "member")
    for path, body in (
        ("/api/v1/auth/dev-login", {"client": "panel", "email": "uye1@demo.example.com"}),
        ("/api/v1/auth/google", {"id_token": "google:uye1@demo.example.com", "client": "panel"}),
    ):
        response = api.client.post(path, json=body)
        assert response.status_code == 403, path
        assert response.json()["code"] == "panel_not_allowed"
    site = api.client.post(
        "/api/v1/auth/dev-login", json={"client": "site", "email": "uye1@demo.example.com"}
    )
    assert site.status_code == 200


def test_the_audit_log_keeps_panel_roles_only(api: Api) -> None:
    member = api.headers_for("member", "uye@example.com")
    editor = api.headers_for("editor")
    api.client.post("/api/v1/tags", json={"name": "Umut"}, headers=editor)
    api.client.put("/api/v1/works/nothing-here/like", headers=member)
    log = api.client.get("/api/v1/audit-log", headers=api.headers_for()).json()
    emails = {row["email"] for row in log}
    assert "editor@example.com" in emails
    assert "uye@example.com" not in emails
