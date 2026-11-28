"""Spec 0006: the writer sign-up details (private, consent for the pastor's name) and the home
page's picks."""

import pytest

from tests.integration.conftest import Api

pytestmark = pytest.mark.integration

V1 = "/api/v1"
FORM = {"fields": ["poet"], "accuracy_confirmed": True}


def test_the_accuracy_box_must_be_ticked(api: Api) -> None:
    poet = api.headers_for("creator", "sair@example.com")
    response = api.client.put(
        f"{V1}/me/creator", json=FORM | {"accuracy_confirmed": False}, headers=poet
    )
    assert response.status_code == 422
    assert response.json()["code"] == "accuracy_confirmation_required"


def test_a_pastor_name_needs_explicit_consent_and_clearing_it_withdraws(api: Api) -> None:
    poet = api.headers_for("creator", "sair@example.com")
    path = f"{V1}/me/creator"
    refused = api.client.put(path, json=FORM | {"pastor_name": "Peder Ornek"}, headers=poet)
    assert refused.status_code == 422
    assert refused.json()["code"] == "special_data_consent_required"
    saved = api.client.put(
        path,
        json=FORM
        | {
            "pastor_name": "Peder Ornek",
            "special_data_consent": True,
            "birth_date": "1990-05-01",
            "city": "Istanbul",
            "display_name": "Isik Sair",
            "full_name": "Ali Veli",
        },
        headers=poet,
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["pastor_name"] == "Peder Ornek"
    assert body["special_data_consent"] is True
    assert body["birth_date"] == "1990-05-01"
    assert body["name"] == "Isik Sair"
    assert body["full_name"] == "Ali Veli"
    cleared = api.client.put(path, json=FORM | {"pastor_name": ""}, headers=poet)
    assert cleared.json()["pastor_name"] == ""
    assert cleared.json()["special_data_consent"] is False
    future = api.client.put(path, json=FORM | {"birth_date": "2999-01-01"}, headers=poet)
    assert future.json()["code"] == "birth_date_invalid"


def test_private_details_never_reach_the_site(api: Api) -> None:
    poet = api.headers_for("creator", "sair@example.com")
    profile = api.client.put(
        f"{V1}/me/creator",
        json=FORM | {"pastor_name": "Peder Ornek", "special_data_consent": True, "city": "Izmir"},
        headers=poet,
    ).json()
    public = api.client.get(f"{V1}/authors/{profile['slug']}", headers=api.site)
    assert public.status_code == 200
    text = public.text
    assert "Peder Ornek" not in text
    assert "Izmir" not in text
    assert "pastor" not in text


def test_discover_picks_the_most_liked_published_work(api: Api) -> None:
    empty = api.client.get(f"{V1}/discover", headers=api.site)
    assert empty.status_code == 200
    assert empty.json() == {"favorite": None, "top_creator": None, "top_image": None}
    poet = api.headers_for("creator", "sair@example.com")
    api.client.put(f"{V1}/me/creator", json=FORM, headers=poet)
    editor = api.headers_for("editor")
    slugs = []
    for title in ("Bir", "Iki"):
        slug = api.client.post(
            f"{V1}/me/works",
            json={"kind": "poem", "title": title, "body_html": "<p>dize</p>"},
            headers=poet,
        ).json()["slug"]
        api.client.post(
            f"{V1}/me/works/{slug}/submit", json={"rights_declared": True}, headers=poet
        )
        api.client.post(f"{V1}/moderation/works/{slug}/approve", headers=editor)
        slugs.append(slug)
    for email in ("a@example.com", "b@example.com"):
        member = api.headers_for("member", email)
        api.client.put(f"{V1}/works/{slugs[1]}/like", headers=member)
    picks = api.client.get(f"{V1}/discover", headers=api.site).json()
    assert picks["favorite"]["slug"] == slugs[1]
    assert picks["top_creator"]["name"]
    assert picks["top_image"] is None
