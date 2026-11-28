"""Spec 0004: a creator's own works, the kind rules, submitting and moderation."""

from collections.abc import Callable

import pytest

from tests.integration.conftest import Api
from tests.support import jpeg, mp3

pytestmark = pytest.mark.integration

ME = "/api/v1/me"


def _creator(api: Api, email: str, fields: list[str]) -> dict[str, str]:
    headers = api.headers_for("creator", email)
    response = api.client.put(
        f"{ME}/creator", json={"fields": fields, "accuracy_confirmed": True}, headers=headers
    )
    assert response.status_code == 200, response.text
    return headers


def test_first_visit_makes_a_profile_and_fields_decide_the_kinds(api: Api) -> None:
    headers = api.headers_for("creator", "sair@example.com")
    first = api.client.get(f"{ME}/creator", headers=headers)
    assert first.status_code == 200
    assert first.json()["fields"] == []
    assert first.json()["allowed_kinds"] == []
    updated = api.client.put(
        f"{ME}/creator",
        json={"fields": ["poet", "musician"], "accuracy_confirmed": True},
        headers=headers,
    )
    assert updated.json()["allowed_kinds"] == ["poem", "hymn"]
    empty = api.client.put(
        f"{ME}/creator", json={"fields": [], "accuracy_confirmed": True}, headers=headers
    )
    assert empty.status_code == 422


def test_a_creator_uploads_only_the_kinds_of_their_fields(api: Api) -> None:
    poet = _creator(api, "sair@example.com", ["poet"])
    created = api.client.post(
        f"{ME}/works", json={"kind": "poem", "title": "Isik", "body_html": "<p>x</p>"}, headers=poet
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "draft"
    assert created.json()["kind"] == "poem"
    profile = api.client.get(f"{ME}/creator", headers=poet).json()
    assert [a["slug"] for a in created.json()["authors"]] == [profile["slug"]]
    refused = api.client.post(f"{ME}/works", json={"kind": "hymn", "title": "X"}, headers=poet)
    assert refused.status_code == 422
    assert refused.json()["code"] == "kind_not_allowed"
    # The creator may not set the status nor touch fields outside their form.
    assert (
        api.client.post(
            f"{ME}/works", json={"kind": "poem", "title": "Y", "status": "published"}, headers=poet
        ).status_code
        == 422
    )


def test_a_creator_never_sees_or_edits_someone_elses_work(api: Api) -> None:
    poet = _creator(api, "sair@example.com", ["poet"])
    other = _creator(api, "baska@example.com", ["poet"])
    slug = api.client.post(
        f"{ME}/works", json={"kind": "poem", "title": "Benim"}, headers=poet
    ).json()["slug"]
    assert api.client.get(f"{ME}/works/{slug}", headers=other).status_code == 404
    assert (
        api.client.patch(f"{ME}/works/{slug}", json={"title": "Ele"}, headers=other).status_code
        == 404
    )
    assert api.client.delete(f"{ME}/works/{slug}", headers=other).status_code == 404
    assert api.client.get(f"{ME}/works", headers=other).json()["total"] == 0
    assert api.client.get(f"{ME}/works", headers=poet).json()["total"] == 1


def test_a_hymn_needs_audio_and_cover_and_the_rights_declaration(
    api: Api, upload: Callable[..., str]
) -> None:
    musician = _creator(api, "muzisyen@example.com", ["musician"])
    slug = api.client.post(
        f"{ME}/works", json={"kind": "hymn", "title": "Yol"}, headers=musician
    ).json()["slug"]
    submit = f"{ME}/works/{slug}/submit"
    no_rights = api.client.post(submit, json={"rights_declared": False}, headers=musician)
    assert no_rights.json()["code"] == "rights_declaration_required"
    no_audio = api.client.post(submit, json={"rights_declared": True}, headers=musician)
    assert no_audio.json()["code"] == "audio_required"
    audio = upload("audio", mp3(), "ilahi.mp3", musician)
    cover = upload("image", jpeg(), "kapak.jpg", musician)
    patched = api.client.patch(
        f"{ME}/works/{slug}",
        json={"audio_file_id": audio, "cover_file_id": cover, "external_url": "javascript:x"},
        headers=musician,
    )
    assert patched.json()["code"] == "external_url_invalid"
    patched = api.client.patch(
        f"{ME}/works/{slug}",
        json={"audio_file_id": audio, "cover_file_id": cover},
        headers=musician,
    )
    assert patched.status_code == 200, patched.text
    submitted = api.client.post(submit, json={"rights_declared": True}, headers=musician)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "pending"
    assert api.client.get(f"/api/v1/articles/{slug}", headers=api.site).status_code == 404


def test_moderation_approves_or_rejects_with_a_note(api: Api) -> None:
    poet = _creator(api, "sair@example.com", ["poet"])
    slugs = []
    for title in ("Bir", "Iki"):
        slug = api.client.post(
            f"{ME}/works",
            json={"kind": "poem", "title": title, "body_html": "<p>dize</p>"},
            headers=poet,
        ).json()["slug"]
        sent = api.client.post(
            f"{ME}/works/{slug}/submit", json={"rights_declared": True}, headers=poet
        )
        assert sent.json()["status"] == "pending"
        slugs.append(slug)
    assert api.client.get("/api/v1/moderation/works", headers=poet).status_code == 403
    editor = api.headers_for("editor")
    queue = api.client.get("/api/v1/moderation/works", headers=editor).json()
    assert sorted(item["slug"] for item in queue["items"]) == sorted(slugs)
    approved = api.client.post(f"/api/v1/moderation/works/{slugs[0]}/approve", headers=editor)
    assert approved.json()["status"] == "published"
    assert api.client.get(f"/api/v1/articles/{slugs[0]}", headers=api.site).status_code == 200
    reject = f"/api/v1/moderation/works/{slugs[1]}/reject"
    assert api.client.post(reject, json={"note": ""}, headers=editor).status_code == 422
    rejected = api.client.post(reject, json={"note": "Telif belirsiz"}, headers=editor)
    assert rejected.json()["status"] == "rejected"
    mine = api.client.get(f"{ME}/works/{slugs[1]}", headers=poet).json()
    assert mine["review_note"] == "Telif belirsiz"
    again = api.client.post(
        f"{ME}/works/{slugs[1]}/submit", json={"rights_declared": True}, headers=poet
    )
    assert again.json()["status"] == "pending"
    assert again.json()["review_note"] == ""


def test_a_trusted_creator_publishes_without_review(api: Api) -> None:
    poet = _creator(api, "sair@example.com", ["poet"])
    profile = api.client.get(f"{ME}/creator", headers=poet).json()
    admin = api.headers_for("admin")
    path = f"/api/v1/moderation/creators/{profile['slug']}"
    assert api.client.patch(path, json={"is_trusted": True}, headers=poet).status_code == 403
    editor = api.headers_for("editor", "editor2@example.com")
    assert api.client.patch(path, json={"is_trusted": True}, headers=editor).status_code == 403
    trusted = api.client.patch(path, json={"is_trusted": True}, headers=admin)
    assert trusted.status_code == 200, trusted.text
    assert trusted.json()["is_trusted"] is True
    slug = api.client.post(
        f"{ME}/works",
        json={"kind": "poem", "title": "Hemen", "body_html": "<p>x</p>"},
        headers=poet,
    ).json()["slug"]
    sent = api.client.post(
        f"{ME}/works/{slug}/submit", json={"rights_declared": True}, headers=poet
    )
    assert sent.json()["status"] == "published"


def test_editing_a_published_work_sends_it_back_to_review(api: Api) -> None:
    poet = _creator(api, "sair@example.com", ["poet"])
    slug = api.client.post(
        f"{ME}/works",
        json={"kind": "poem", "title": "Bir", "body_html": "<p>dize</p>"},
        headers=poet,
    ).json()["slug"]
    api.client.post(f"{ME}/works/{slug}/submit", json={"rights_declared": True}, headers=poet)
    editor = api.headers_for("editor")
    api.client.post(f"/api/v1/moderation/works/{slug}/approve", headers=editor)
    assert api.client.get(f"/api/v1/articles/{slug}", headers=api.site).status_code == 200
    edited = api.client.patch(
        f"{ME}/works/{slug}", json={"body_html": "<p>baska bir sey</p>"}, headers=poet
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["status"] == "pending"
    # The new content is not on the site until a moderator approves it again.
    assert api.client.get(f"/api/v1/articles/{slug}", headers=api.site).status_code == 404
    queue = api.client.get("/api/v1/moderation/works", headers=editor).json()
    assert slug in [item["slug"] for item in queue["items"]]


def test_a_hymn_is_never_published_without_audio(api: Api, upload: Callable[..., str]) -> None:
    editor = api.headers_for("editor", "ed@example.com")
    draft = api.client.post(f"{ME}/works", json={"kind": "hymn", "title": "Sessiz"}, headers=editor)
    assert draft.status_code == 201, draft.text
    silent = api.client.patch(
        f"/api/v1/articles/{draft.json()['slug']}", json={"status": "published"}, headers=editor
    )
    assert silent.status_code == 422
    assert silent.json()["code"] == "audio_required"

    musician = _creator(api, "muzisyen@example.com", ["musician"])
    audio = upload("audio", mp3(), "ilahi.mp3", musician)
    cover = upload("image", jpeg(), "kapak.jpg", musician)
    slug = api.client.post(
        f"{ME}/works",
        json={"kind": "hymn", "title": "Yol", "audio_file_id": audio, "cover_file_id": cover},
        headers=musician,
    ).json()["slug"]
    sent = api.client.post(
        f"{ME}/works/{slug}/submit", json={"rights_declared": True}, headers=musician
    )
    assert sent.json()["status"] == "pending"
    # The audio is removed while the hymn waits for review: it cannot be approved like that.
    api.client.patch(f"{ME}/works/{slug}", json={"audio_file_id": None}, headers=musician)
    approve = api.client.post(f"/api/v1/moderation/works/{slug}/approve", headers=editor)
    assert approve.status_code == 422
    assert approve.json()["code"] == "audio_required"
