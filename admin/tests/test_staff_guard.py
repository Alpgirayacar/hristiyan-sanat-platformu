"""Creators see only their own pages in the panel: every staff page answers 403 before any backend
call, also pages added later (closed by default). The backend still checks every call itself."""

import httpx
import pytest
import respx
from flask import Flask
from flask.testing import FlaskClient

from app.security import CREATOR_BLUEPRINTS, CREATOR_ENDPOINTS, PUBLIC_ENDPOINTS
from tests.conftest import API, sign_in_session

STAFF_PAGES = (
    "/articles",
    "/tags",
    "/categories",
    "/authors",
    "/messages",
    "/applications",
    "/settings",
    "/redirects",
    "/users",
    "/users/audit-log",
    "/visits",
    "/moderation",
)


@pytest.mark.parametrize("path", STAFF_PAGES)
def test_a_creator_gets_403_on_staff_pages_without_a_backend_call(
    client: FlaskClient, api: respx.MockRouter, ui_texts: dict[str, str], path: str
) -> None:
    sign_in_session(client, role="creator")
    response = client.get(path)
    assert response.status_code == 403
    assert ui_texts["forbidden"] in response.get_data(as_text=True)
    assert not api.calls


def test_a_creator_still_reaches_their_own_works(
    client: FlaskClient, api: respx.MockRouter
) -> None:
    sign_in_session(client, role="creator")
    assert client.get("/").headers["Location"] == "/my"
    works = api.get(url__startswith=f"{API}/me/").mock(
        return_value=httpx.Response(403, json={"status": 403, "code": "forbidden_role"})
    )
    # Past the guard: the request reaches the backend (which answers for itself).
    client.get("/my")
    assert works.called


def test_an_editor_still_reaches_staff_pages(client: FlaskClient, api: respx.MockRouter) -> None:
    sign_in_session(client, role="editor")
    api.get(f"{API}/tags").mock(return_value=httpx.Response(200, json=[]))
    assert client.get("/tags").status_code == 200


def test_every_page_a_creator_may_open_is_listed_on_purpose(app: Flask) -> None:
    """A new blueprint or page is staff-only unless it is added to the creator lists here."""
    opened = sorted(
        rule.endpoint
        for rule in app.url_map.iter_rules()
        if rule.endpoint not in PUBLIC_ENDPOINTS
        and (
            rule.endpoint.split(".")[0] in CREATOR_BLUEPRINTS or rule.endpoint in CREATOR_ENDPOINTS
        )
    )
    assert opened == sorted(
        [
            "auth.logout",
            "dashboard.index",
            "works.create",
            "works.delete",
            "works.edit",
            "works.mine",
            "works.new",
            "works.profile",
            "works.save_profile",
            "works.submit",
            "works.update",
        ]
    )
