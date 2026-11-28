"""Spec 0005: likes, saves and follows of signed-in members."""

import pytest

from tests.integration.conftest import Api

pytestmark = pytest.mark.integration

V1 = "/api/v1"


def _published_poem(api: Api) -> tuple[str, str, dict[str, str]]:
    """(work slug, creator slug, creator headers) of a published poem."""
    poet = api.headers_for("creator", "sair@example.com")
    api.client.put(
        f"{V1}/me/creator", json={"fields": ["poet"], "accuracy_confirmed": True}, headers=poet
    )
    slug = api.client.post(
        f"{V1}/me/works",
        json={"kind": "poem", "title": "Isik", "body_html": "<p>dize</p>"},
        headers=poet,
    ).json()["slug"]
    api.client.post(f"{V1}/me/works/{slug}/submit", json={"rights_declared": True}, headers=poet)
    editor = api.headers_for("editor")
    approved = api.client.post(f"{V1}/moderation/works/{slug}/approve", headers=editor)
    assert approved.status_code == 200, approved.text
    creator = api.client.get(f"{V1}/me/creator", headers=poet).json()["slug"]
    return slug, creator, poet


def test_likes_are_counted_once_and_can_be_taken_back(api: Api) -> None:
    slug, _, _ = _published_poem(api)
    member = api.headers_for("member", "uye@example.com")
    for _ in range(2):  # a double click
        state = api.client.put(f"{V1}/works/{slug}/like", headers=member)
        assert state.status_code == 200, state.text
    assert state.json() == {"liked": True, "saved": False, "like_count": 1, "following": []}
    other = api.headers_for("member", "uye2@example.com")
    assert api.client.put(f"{V1}/works/{slug}/like", headers=other).json()["like_count"] == 2
    for _ in range(2):
        state = api.client.delete(f"{V1}/works/{slug}/like", headers=member)
    assert state.json()["liked"] is False
    assert state.json()["like_count"] == 1
    listed = api.client.get(f"{V1}/articles/{slug}", headers=api.site).json()
    assert listed["like_count"] == 1


def test_saved_works_are_listed_and_drafts_cannot_be_liked(api: Api) -> None:
    slug, _, poet = _published_poem(api)
    member = api.headers_for("member", "uye@example.com")
    assert api.client.put(f"{V1}/works/{slug}/save", headers=member).json()["saved"] is True
    saved = api.client.get(f"{V1}/me/saved", headers=member).json()
    assert [item["slug"] for item in saved["items"]] == [slug]
    draft = api.client.post(
        f"{V1}/me/works", json={"kind": "poem", "title": "Taslak"}, headers=poet
    ).json()["slug"]
    assert api.client.put(f"{V1}/works/{draft}/like", headers=member).status_code == 404
    assert api.client.put(f"{V1}/works/{draft}/save", headers=member).status_code == 404
    assert api.client.put(f"{V1}/works/{slug}/like").status_code == 401


def test_following_a_creator_but_never_oneself(api: Api) -> None:
    slug, creator, poet = _published_poem(api)
    member = api.headers_for("member", "uye@example.com")
    followed = api.client.put(f"{V1}/creators/{creator}/follow", headers=member)
    assert followed.status_code == 200, followed.text
    assert followed.json()["following"] is True
    state = api.client.get(f"{V1}/me/work-state/{slug}", headers=member).json()
    assert state["following"] == [creator]
    names = [c["slug"] for c in api.client.get(f"{V1}/me/following", headers=member).json()]
    assert names == [creator]
    self_follow = api.client.put(f"{V1}/creators/{creator}/follow", headers=poet)
    assert self_follow.status_code == 422
    assert self_follow.json()["code"] == "cannot_follow_self"
    unfollowed = api.client.delete(f"{V1}/creators/{creator}/follow", headers=member)
    assert unfollowed.json()["following"] is False
