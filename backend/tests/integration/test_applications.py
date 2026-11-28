"""Spec 0008: the creator sign-up form on the site, approved or rejected in the panel."""

import pytest

from tests.integration.conftest import Api

pytestmark = pytest.mark.integration

V1 = "/api/v1"
PATH = f"{V1}/creator-applications"
FORM = {
    "email": "Yeni.Sair@Example.com",
    "display_name": "Yeni Sair",
    "full_name": "Ayse Yilmaz",
    "fields": ["poet", "writer"],
    "accuracy_confirmed": True,
    "bio": "Umut uzerine siirler.",
    "pastor_name": "Peder Ornek",
    "special_data_consent": True,
    "birth_date": "1991-03-04",
    "city": "Izmir",
}


def _apply(api: Api, **change: object) -> dict[str, object]:
    response = api.client.post(PATH, json=FORM | change, headers=api.site)
    return {"status": response.status_code, **response.json()}


def test_anyone_applies_from_the_site_and_admins_see_it(api: Api) -> None:
    created = _apply(api)
    assert created["status"] == 201, created
    # Not from an anonymous caller: the site key is required.
    assert api.client.post(PATH, json=FORM).status_code in (401, 403)
    admin = api.headers_for("admin")
    listed = api.client.get(PATH, headers=admin).json()
    assert listed["total"] == 1
    item = listed["items"][0]
    assert item["email"] == "yeni.sair@example.com"
    assert item["status"] == "pending"
    assert item["fields"] == ["poet", "writer"]
    assert item["pastor_name"] == "Peder Ornek"
    assert item["special_data_consent_at"] is not None
    # Editors moderate works, not people.
    editor = api.headers_for("editor")
    assert api.client.get(PATH, headers=editor).status_code == 403


def test_the_form_follows_the_profile_rules(api: Api) -> None:
    assert _apply(api, accuracy_confirmed=False)["code"] == "accuracy_confirmation_required"
    assert _apply(api, special_data_consent=False)["code"] == "special_data_consent_required"
    assert _apply(api, birth_date="2999-01-01")["code"] == "birth_date_invalid"
    assert _apply(api, display_name="   ")["status"] == 422
    assert _apply(api, fields=[])["status"] == 422


def test_one_waiting_application_per_address_and_none_for_an_account(api: Api) -> None:
    assert _apply(api)["status"] == 201
    again = _apply(api, email="yeni.sair@example.com")
    assert again["status"] == 409
    assert again["code"] == "application_pending"
    api.headers_for("creator", "var.olan@example.com")
    taken = _apply(api, email="var.olan@example.com")
    assert taken["status"] == 409
    assert taken["code"] == "account_exists"


def test_approving_opens_a_creator_account_with_the_form_as_its_profile(api: Api) -> None:
    application_id = _apply(api)["id"]
    refused = api.client.post(
        f"{V1}/auth/google", json={"id_token": "google:yeni.sair@example.com", "client": "panel"}
    )
    assert refused.status_code == 403
    admin = api.headers_for("admin")
    approved = api.client.post(f"{PATH}/{application_id}/approve", headers=admin)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    signed_in = api.client.post(
        f"{V1}/auth/google", json={"id_token": "google:yeni.sair@example.com", "client": "panel"}
    )
    assert signed_in.status_code == 200, signed_in.text
    creator = {"Authorization": f"Bearer {signed_in.json()['access_token']}"}
    profile = api.client.get(f"{V1}/me/creator", headers=creator).json()
    assert profile["name"] == "Yeni Sair"
    assert profile["full_name"] == "Ayse Yilmaz"
    assert profile["fields"] == ["poet", "writer"]
    assert profile["pastor_name"] == "Peder Ornek"
    assert profile["special_data_consent"] is True
    assert profile["city"] == "Izmir"
    assert "poem" in profile["allowed_kinds"]
    # Private details never reach the site.
    public = api.client.get(f"{V1}/authors/{profile['slug']}", headers=api.site).text
    assert "Peder Ornek" not in public
    assert "Izmir" not in public
    # Decided once.
    again = api.client.post(f"{PATH}/{application_id}/approve", headers=admin)
    assert again.json()["code"] == "application_decided"


def test_rejecting_keeps_the_note_and_opens_no_account(api: Api) -> None:
    application_id = _apply(api)["id"]
    admin = api.headers_for("admin")
    rejected = api.client.post(
        f"{PATH}/{application_id}/reject", json={"note": "Ornek eser ekleyin."}, headers=admin
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["review_note"] == "Ornek eser ekleyin."
    refused = api.client.post(
        f"{V1}/auth/google", json={"id_token": "google:yeni.sair@example.com", "client": "panel"}
    )
    assert refused.status_code == 403
    # A rejected applicant may apply again.
    assert _apply(api)["status"] == 201
