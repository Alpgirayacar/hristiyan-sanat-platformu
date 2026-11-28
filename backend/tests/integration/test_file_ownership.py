"""Spec 0007: a creator links only their own uploads to their works (or keeps the current file)."""

from collections.abc import Callable

import pytest
from sqlalchemy import Engine, text

from tests.integration.conftest import Api
from tests.support import jpeg, mp3

pytestmark = pytest.mark.integration

ME = "/api/v1/me"


def _creator(api: Api, email: str, fields: list[str]) -> dict[str, str]:
    headers = api.headers_for("creator", email)
    # The writer form needs the accuracy confirmation (spec 0006, CALMIH writer form).
    body = {"fields": fields, "accuracy_confirmed": True}
    response = api.client.put(f"{ME}/creator", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return headers


def _new_poem(api: Api, headers: dict[str, str], **extra: object) -> str:
    response = api.client.post(
        f"{ME}/works", json={"kind": "poem", "title": "Siir", **extra}, headers=headers
    )
    assert response.status_code == 201, response.text
    return str(response.json()["slug"])


def test_every_upload_records_the_uploading_user(
    api: Api, upload: Callable[..., str], engine: Engine
) -> None:
    poet = _creator(api, "sair@example.com", ["poet"])
    file_id = upload("image", jpeg(), "kapak.jpg", poet)
    with engine.connect() as connection:
        uploader = connection.execute(
            text(
                "SELECT u.email FROM stored_files f JOIN users u ON u.id = f.uploaded_by_user_id"
                " WHERE f.public_id = CAST(:id AS uuid)"
            ),
            {"id": file_id},
        ).scalar_one()
    assert uploader == "sair@example.com"


def test_a_creator_cannot_create_a_work_with_someone_elses_file(
    api: Api, upload: Callable[..., str]
) -> None:
    owner = _creator(api, "cizer@example.com", ["illustrator"])
    cover = upload("image", jpeg(), "kapak.jpg", owner)
    musician = _creator(api, "muzisyen@example.com", ["musician"])
    audio = upload("audio", mp3(), "ilahi.mp3", musician)
    thief = _creator(api, "sair@example.com", ["poet", "musician"])

    for body in (
        {"kind": "poem", "title": "Calinti", "cover_file_id": cover},
        {"kind": "hymn", "title": "Calinti", "audio_file_id": audio},
    ):
        response = api.client.post(f"{ME}/works", json=body, headers=thief)
        assert response.status_code == 404
        assert response.json()["code"] == "file_not_found"
    assert api.client.get(f"{ME}/works", headers=thief).json()["total"] == 0


def test_a_creator_cannot_put_someone_elses_file_into_their_work(
    api: Api, upload: Callable[..., str]
) -> None:
    owner = _creator(api, "cizer@example.com", ["illustrator"])
    cover = upload("image", jpeg(), "kapak.jpg", owner)
    thief = _creator(api, "sair@example.com", ["poet"])
    slug = _new_poem(api, thief)

    response = api.client.patch(
        f"{ME}/works/{slug}", json={"title": "Yeni", "cover_file_id": cover}, headers=thief
    )
    assert response.status_code == 404
    assert response.json()["code"] == "file_not_found"
    work = api.client.get(f"{ME}/works/{slug}", headers=thief).json()
    assert work["cover"] is None
    assert work["title"] == "Siir"  # nothing of the refused change was saved


def test_a_file_id_seen_on_the_public_site_cannot_be_reused(
    api: Api, upload: Callable[..., str]
) -> None:
    editor = api.headers_for("editor", "ed@example.com")
    cover = upload("image", jpeg(), "kapak.jpg", editor)
    published = api.client.post(
        "/api/v1/articles",
        json={"title": "Yayinda", "status": "published", "cover_file_id": cover},
        headers=editor,
    )
    assert published.status_code == 201, published.text  # staff link any file (PB-2)
    seen = api.client.get(f"/api/v1/articles/{published.json()['slug']}", headers=api.site)
    visible_id = seen.json()["cover"]["id"]

    thief = _creator(api, "sair@example.com", ["poet"])
    response = api.client.post(
        f"{ME}/works",
        json={"kind": "poem", "title": "Calinti", "cover_file_id": visible_id},
        headers=thief,
    )
    assert response.status_code == 404


def test_a_creator_links_swaps_and_clears_their_own_files(
    api: Api, upload: Callable[..., str]
) -> None:
    poet = _creator(api, "sair@example.com", ["poet"])
    first = upload("image", jpeg(), "bir.jpg", poet)
    second = upload("image", jpeg(), "iki.jpg", poet)
    slug = _new_poem(api, poet, cover_file_id=first)
    work = api.client.get(f"{ME}/works/{slug}", headers=poet).json()
    assert work["cover"]["id"] == first

    swapped = api.client.patch(f"{ME}/works/{slug}", json={"cover_file_id": second}, headers=poet)
    assert swapped.status_code == 200, swapped.text
    assert swapped.json()["cover"]["id"] == second
    cleared = api.client.patch(f"{ME}/works/{slug}", json={"cover_file_id": None}, headers=poet)
    assert cleared.status_code == 200
    assert cleared.json()["cover"] is None


def test_the_file_a_work_already_has_is_kept_whoever_uploaded_it(
    api: Api, upload: Callable[..., str]
) -> None:
    poet = _creator(api, "sair@example.com", ["poet"])
    slug = _new_poem(api, poet)
    editor = api.headers_for("editor", "ed@example.com")
    cover = upload("image", jpeg(), "kapak.jpg", editor)
    set_by_staff = api.client.patch(
        f"/api/v1/articles/{slug}", json={"cover_file_id": cover}, headers=editor
    )
    assert set_by_staff.status_code == 200, set_by_staff.text

    # The creator's form sends the current cover back unchanged together with a new title.
    resent = api.client.patch(
        f"{ME}/works/{slug}", json={"title": "Yeni", "cover_file_id": cover}, headers=poet
    )
    assert resent.status_code == 200, resent.text
    assert resent.json()["cover"]["id"] == cover
    assert resent.json()["title"] == "Yeni"


def test_an_unknown_file_id_is_still_not_found(api: Api) -> None:
    poet = _creator(api, "sair@example.com", ["poet"])
    response = api.client.post(
        f"{ME}/works",
        json={
            "kind": "poem",
            "title": "Siir",
            "cover_file_id": "00000000-0000-4000-8000-000000000000",
        },
        headers=poet,
    )
    assert response.status_code == 404
    assert response.json()["code"] == "file_not_found"
