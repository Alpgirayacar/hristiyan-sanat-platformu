"""Spec 0004: the creator's area (fields, one form per kind, submit) and the moderation queue."""

import json

import httpx
import respx
from flask.testing import FlaskClient

from app.views.works import html_to_text, text_to_html
from tests.conftest import API, sign_in_session, signed_in_csrf

CREATOR = {
    "slug": "deneme-sair",
    "name": "Deneme Sair",
    "headline": "",
    "bio": "",
    "fields": ["poet", "musician"],
    "is_trusted": False,
    "allowed_kinds": ["poem", "hymn"],
}
EMPTY_PAGE = {"items": [], "total": 0, "limit": 50, "offset": 0}
WORK = {
    "id": 1,
    "title": "Isik",
    "slug": "isik",
    "summary": "",
    "status": "draft",
    "kind": "poem",
    "published_at": None,
    "view_count": 0,
    "category": None,
    "tags": [],
    "authors": [],
    "cover": None,
    "created_at": "2026-11-28T10:00:00Z",
    "updated_at": "2026-11-28T10:00:00Z",
    "body_html": "<p>bir<br>iki</p>",
    "seo_title": "",
    "seo_description": "",
    "audio": None,
    "documents": [],
    "lyrics_html": "",
    "external_url": "",
    "review_note": "",
}


def test_poems_keep_their_line_breaks_and_text_is_escaped() -> None:
    html = text_to_html("bir\niki\n\nuc <b>")
    assert html == "<p>bir<br>iki</p><p>uc &lt;b&gt;</p>"
    assert html_to_text(html) == "bir\niki\n\nuc <b>"


def test_a_creator_without_fields_is_sent_to_choose_them(
    client: FlaskClient, api: respx.MockRouter
) -> None:
    sign_in_session(client, role="creator")
    api.get(f"{API}/me/creator").mock(
        return_value=httpx.Response(200, json=CREATOR | {"fields": [], "allowed_kinds": []})
    )
    response = client.get("/my")
    assert response.status_code == 302
    assert response.headers["Location"] == "/my/profile"


def test_the_start_page_of_a_creator_is_their_works_with_upload_buttons(
    client: FlaskClient, api: respx.MockRouter
) -> None:
    sign_in_session(client, role="creator")
    assert client.get("/").headers["Location"] == "/my"
    api.get(f"{API}/me/creator").mock(return_value=httpx.Response(200, json=CREATOR))
    api.get(f"{API}/me/works").mock(return_value=httpx.Response(200, json=EMPTY_PAGE))
    page = client.get("/my").get_data(as_text=True)
    assert "/my/new/poem" in page
    assert "/my/new/hymn" in page
    assert "/my/new/article" not in page
    # Staff screens are not in a creator's menu.
    assert 'href="/articles"' not in page
    assert 'href="/moderation"' not in page


def test_a_hymn_form_asks_for_audio_cover_and_lyrics(
    client: FlaskClient, api: respx.MockRouter
) -> None:
    sign_in_session(client, role="creator")
    api.get(f"{API}/categories").mock(return_value=httpx.Response(200, json=[]))
    page = client.get("/my/new/hymn").get_data(as_text=True)
    assert 'name="audio"' in page
    assert 'name="cover"' in page
    assert 'name="lyrics"' in page
    # A hymn cannot be published without its audio: the form asks for it up front.
    assert 'name="audio" accept="audio/mpeg,.mp3" required' in page
    poem = client.get("/my/new/poem").get_data(as_text=True)
    assert 'name="audio"' not in poem
    assert 'name="lyrics"' not in poem


def test_creating_a_poem_sends_the_kind_and_html(
    client: FlaskClient, api: respx.MockRouter
) -> None:
    sign_in_session(client, role="creator")
    created = api.post(f"{API}/me/works").mock(return_value=httpx.Response(201, json=WORK))
    token = signed_in_csrf(client)
    response = client.post(
        "/my/new/poem", data={"csrf_token": token, "title": "Isik", "body": "bir\niki"}
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/my/isik"
    body = json.loads(created.calls.last.request.content)
    assert body["kind"] == "poem"
    assert body["body_html"] == "<p>bir<br>iki</p>"
    assert "status" not in body


def test_submit_sends_the_rights_declaration(client: FlaskClient, api: respx.MockRouter) -> None:
    sign_in_session(client, role="creator")
    submit = api.post(f"{API}/me/works/isik/submit").mock(
        return_value=httpx.Response(200, json=WORK | {"status": "pending"})
    )
    token = signed_in_csrf(client)
    response = client.post("/my/isik/submit", data={"csrf_token": token, "rights_declared": "1"})
    assert response.status_code == 302
    assert json.loads(submit.calls.last.request.content) == {"rights_declared": True}


def test_moderation_is_for_editors_only(client: FlaskClient, api: respx.MockRouter) -> None:
    sign_in_session(client, role="creator")
    assert client.get("/moderation").status_code == 403
    sign_in_session(client, role="editor")
    api.get(f"{API}/moderation/works").mock(
        return_value=httpx.Response(
            200, json=EMPTY_PAGE | {"items": [WORK | {"status": "pending"}], "total": 1}
        )
    )
    page = client.get("/moderation").get_data(as_text=True)
    assert "/moderation/isik" in page


def test_rejecting_sends_the_note(client: FlaskClient, api: respx.MockRouter) -> None:
    sign_in_session(client, role="editor")
    reject = api.post(f"{API}/moderation/works/isik/reject").mock(
        return_value=httpx.Response(200, json=WORK | {"status": "rejected"})
    )
    token = signed_in_csrf(client)
    response = client.post(
        "/moderation/isik/reject", data={"csrf_token": token, "note": "Telif belirsiz"}
    )
    assert response.status_code == 302
    assert json.loads(reject.calls.last.request.content) == {"note": "Telif belirsiz"}


def test_the_writer_form_sends_the_signup_details(
    client: FlaskClient, api: respx.MockRouter
) -> None:
    sign_in_session(client, role="creator")
    saved = api.put(f"{API}/me/creator").mock(return_value=httpx.Response(200, json=CREATOR))
    token = signed_in_csrf(client)
    response = client.post(
        "/my/profile",
        data={
            "csrf_token": token,
            "display_name": "Isik Sair",
            "fields": ["poet", "unknown"],
            "pastor_name": "Peder Ornek",
            "special_data_consent": "1",
            "birth_date": "1990-05-01",
            "city": "Izmir",
            "accuracy_confirmed": "1",
        },
    )
    assert response.status_code == 302
    body = json.loads(saved.calls.last.request.content)
    assert body["fields"] == ["poet"]
    assert body["pastor_name"] == "Peder Ornek"
    assert body["special_data_consent"] is True
    assert body["accuracy_confirmed"] is True
    assert body["birth_date"] == "1990-05-01"
