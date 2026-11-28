"""Spec 0008: the creator sign-up form on the site."""

import json
import re

import httpx
import respx
from fastapi.testclient import TestClient

from tests.conftest import APPLICATIONS_URL

PATH = "/uretici-ol"
FORM = {
    "display_name": "Yeni Sair",
    "email": "yeni@example.com",
    "fields": ["poet", "writer"],
    "full_name": "Ayse Yilmaz",
    "birth_date": "1991-03-04",
    "city": "Izmir",
    "bio": "Siirler",
    "accuracy_confirmed": "1",
}


def _token(client: TestClient) -> str:
    response = client.get(PATH)
    assert response.status_code == 200
    assert "page-signup" in response.text
    match = re.search(r'name="csrf_token" value="([^"]+)"', response.text)
    assert match
    return match.group(1)


def test_the_header_button_opens_the_form(client: TestClient, api: respx.MockRouter) -> None:
    html = client.get(PATH).text
    assert 'href="/uretici-ol"' in html
    assert "writer-form" in html


def test_without_csrf_nothing_is_sent(client: TestClient, api: respx.MockRouter) -> None:
    route = api.post(APPLICATIONS_URL).mock(return_value=httpx.Response(201, json={"id": 1}))
    assert client.post(PATH, data=FORM).status_code == 403
    assert not route.called


def test_a_valid_form_reaches_the_backend(client: TestClient, api: respx.MockRouter) -> None:
    route = api.post(APPLICATIONS_URL).mock(return_value=httpx.Response(201, json={"id": 1}))
    response = client.post(PATH, data=FORM | {"csrf_token": _token(client)})
    assert response.status_code == 200
    assert 'data-signup="sent"' in response.text
    sent = json.loads(route.calls.last.request.content)
    assert sent["fields"] == ["writer", "poet"]
    assert sent["accuracy_confirmed"] is True
    assert sent["special_data_consent"] is False
    assert sent["birth_date"] == "1991-03-04"
    assert sent["remote_ip"] == "testclient"


def test_a_pastor_name_without_consent_is_stopped_here(
    client: TestClient, api: respx.MockRouter
) -> None:
    route = api.post(APPLICATIONS_URL).mock(return_value=httpx.Response(201, json={"id": 1}))
    data = FORM | {"csrf_token": _token(client), "pastor_name": "Peder"}
    response = client.post(PATH, data=data)
    assert response.status_code == 400
    assert 'data-code="special_data_consent_required"' in response.text
    assert 'value="Peder"' in response.text  # what was typed comes back
    assert not route.called


def test_the_backend_refusal_is_explained(client: TestClient, api: respx.MockRouter) -> None:
    api.post(APPLICATIONS_URL).mock(
        return_value=httpx.Response(409, json={"code": "application_pending"})
    )
    response = client.post(PATH, data=FORM | {"csrf_token": _token(client)})
    assert response.status_code == 409
    assert 'data-code="application_pending"' in response.text


def test_honeypot_drops_the_form(client: TestClient, api: respx.MockRouter) -> None:
    route = api.post(APPLICATIONS_URL).mock(return_value=httpx.Response(201, json={"id": 1}))
    data = FORM | {"csrf_token": _token(client), "website": "http://spam.test"}
    assert client.post(PATH, data=data).status_code == 200
    assert not route.called
